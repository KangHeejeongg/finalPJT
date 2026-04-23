import { useCallback, useRef, useState } from 'react';

export function useHolistic() {
  const holisticRef = useRef(null);
  const [isModelReady, setIsModelReady] = useState(false);

  // 앱 시작 시 1회 호출 — WASM + 모델 파일 로드
  const initHolistic = useCallback(async () => {
    if (holisticRef.current) return;

    const holistic = new window.Holistic({
      locateFile: file =>
        `https://cdn.jsdelivr.net/npm/@mediapipe/holistic@0.5.1675471629/${file}`,
    });
    holistic.setOptions({
      modelComplexity: 0,
      smoothLandmarks: true,
      refineFaceLandmarks: true,
      minDetectionConfidence: 0.5,
      minTrackingConfidence: 0.5,
    });

    // 빈 캔버스로 워밍업하여 모델 로딩을 미리 트리거
    await new Promise(resolve => {
      holistic.onResults(resolve);
      const c = document.createElement('canvas');
      c.width = 1; c.height = 1;
      holistic.send({ image: c });
    });

    holisticRef.current = holistic;
    setIsModelReady(true);
  }, []);

  /**
   * 녹화된 video 엘리먼트를 프레임별로 순차 처리
   * @param {HTMLVideoElement} videoEl
   * @param {number} fps
   * @param {number} totalFrames  - 녹화 시간으로 계산한 프레임 수
   * @param {(current, total) => void} onProgress
   * @returns {Promise<object[]>}  MediaPipe results 배열
   */
  const processVideo = useCallback(async (videoEl, fps, totalFrames, onProgress) => {
    const holistic = holisticRef.current;
    if (!holistic) throw new Error('Holistic 초기화 안 됨');

    const results = [];
    let resolveFrame;
    holistic.onResults(res => resolveFrame?.(res));

    for (let i = 0; i < totalFrames; i++) {
      videoEl.currentTime = i / fps;

      // seek 완료 대기 (최대 500ms 타임아웃)
      await new Promise(resolve => {
        const timeout = setTimeout(resolve, 500);
        videoEl.addEventListener('seeked', () => { clearTimeout(timeout); resolve(); }, { once: true });
      });

      // MediaPipe 추론 결과 대기
      const res = await new Promise(resolve => {
        resolveFrame = resolve;
        holistic.send({ image: videoEl });
      });

      results.push(res);
      onProgress?.(i + 1, totalFrames);
    }

    return results;
  }, []);

  return { initHolistic, processVideo, isModelReady };
}
