import { useCallback, useRef } from 'react';

export function useCamera() {
  const streamRef = useRef(null);

  const videoRefCallback = useCallback((videoEl) => {
    if (!videoEl) {
      streamRef.current?.getTracks().forEach(t => t.stop());
      return;
    }
    navigator.mediaDevices
      .getUserMedia({ video: { width: 640, height: 360, frameRate: 30 }, audio: false })
      .then(stream => {
        streamRef.current = stream;
        videoEl.srcObject = stream;
        videoEl.play().catch(err => console.warn('autoplay 실패:', err));
      })
      .catch(err => console.error('카메라 접근 실패:', err));
  }, []);

  return { videoRefCallback, streamRef };
}
