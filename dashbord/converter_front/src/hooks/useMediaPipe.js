import { useCallback, useRef, useState } from 'react';

export function useMediaPipe() {
  const [isLoading, setIsLoading] = useState(true);
  const listenersRef = useRef(new Set());
  const loadedRef = useRef(false);

  // 컴포넌트가 직접 구독 — React 리렌더 없이 콜백으로 results 수신
  const addResultsListener = useCallback((fn) => {
    listenersRef.current.add(fn);
    return () => listenersRef.current.delete(fn);
  }, []);

  const videoRefCallback = useCallback((videoEl) => {
    if (!videoEl) return;

    const holistic = new window.Holistic({
      locateFile: (file) =>
        `https://cdn.jsdelivr.net/npm/@mediapipe/holistic@0.5.1675471629/${file}`,
    });

    holistic.setOptions({
      modelComplexity: 0,
      smoothLandmarks: true,
      refineFaceLandmarks: true,
      minDetectionConfidence: 0.5,
      minTrackingConfidence: 0.5,
    });

    holistic.onResults((res) => {
      if (!loadedRef.current) {
        loadedRef.current = true;
        setIsLoading(false);
      }
      listenersRef.current.forEach(fn => fn(res));
    });

    const camera = new window.Camera(videoEl, {
      onFrame: async () => { await holistic.send({ image: videoEl }); },
      width: 640,
      height: 360,
      fps: 30,
    });

    camera.start();

    return () => {
      camera.stop();
      holistic.close();
    };
  }, []);

  return { videoRefCallback, addResultsListener, isLoading };
}
