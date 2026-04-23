import { useCallback, useEffect, useRef, useState } from 'react';

export function useHolistic() {
  const holisticRef = useRef(null);
  const initPromiseRef = useRef(null);
  const [isModelReady, setIsModelReady] = useState(false);

  const initHolistic = useCallback(async () => {
    if (holisticRef.current) return holisticRef.current;
    if (initPromiseRef.current) return initPromiseRef.current;

    initPromiseRef.current = (async () => {
      if (!window.Holistic) {
        throw new Error('MediaPipe Holistic script is not loaded');
      }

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

      await new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error('MediaPipe model warmup timed out')), 10000);
        holistic.onResults(() => {
          clearTimeout(timeout);
          resolve();
        });

        const canvas = document.createElement('canvas');
        canvas.width = 1;
        canvas.height = 1;
        holistic.send({ image: canvas }).catch(reject);
      });

      holisticRef.current = holistic;
      setIsModelReady(true);
      return holistic;
    })();

    try {
      return await initPromiseRef.current;
    } catch (err) {
      initPromiseRef.current = null;
      setIsModelReady(false);
      throw err;
    }
  }, []);

  const processVideo = useCallback(async (videoEl, fps, totalFrames, onProgress) => {
    const holistic = holisticRef.current ?? await initHolistic();
    if (!videoEl) throw new Error('Video element is not ready');

    const results = [];
    let resolveFrame;
    holistic.onResults(res => resolveFrame?.(res));

    for (let i = 0; i < totalFrames; i++) {
      videoEl.currentTime = i / fps;

      await new Promise(resolve => {
        const timeout = setTimeout(resolve, 500);
        videoEl.addEventListener('seeked', () => {
          clearTimeout(timeout);
          resolve();
        }, { once: true });
      });

      const res = await new Promise((resolve, reject) => {
        resolveFrame = resolve;
        holistic.send({ image: videoEl }).catch(reject);
      });

      resolveFrame = null;
      results.push(res);
      onProgress?.(i + 1, totalFrames);
    }

    return results;
  }, [initHolistic]);

  useEffect(() => {
    return () => {
      holisticRef.current?.close?.();
      holisticRef.current = null;
      initPromiseRef.current = null;
    };
  }, []);

  return { initHolistic, processVideo, isModelReady };
}
