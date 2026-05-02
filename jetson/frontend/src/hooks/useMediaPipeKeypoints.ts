 import type { Holistic as HolisticInstance, Results } from '@mediapipe/holistic';
import type { RefObject } from 'react';
import { useCallback, useEffect, useRef, useState } from 'react';

import type { SignerFrame } from '@/types/ws';

declare global {
    interface Window {
      Holistic: new (config: { locateFile: (file: string) => string }) => HolisticInstance;
    }
  }

const MEDIAPIPE_BASE_PATH = '/mediapipe';
const TARGET_FPS = 30;
const FRAME_INTERVAL_MS = 1000 / TARGET_FPS;

type UseMediaPipeResult = {
  isReady: boolean;
  isExtracting: boolean;
  errorMessage: string | null;
  startExtraction: (maxDurationSec?: number) => void;
  stopExtraction: () => SignerFrame[];
  cancelExtraction: () => void;
};

export const useMediaPipeKeypoints = (
  videoRef: RefObject<HTMLVideoElement | null>,
): UseMediaPipeResult => {
  const [isReady, setIsReady] = useState(false);
  const [isExtracting, setIsExtracting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const holisticRef = useRef<HolisticInstance | null>(null);
  const framesRef = useRef<SignerFrame[]>([]);
  const lastFrameTimeRef = useRef(0);
  const rafIdRef = useRef<number | null>(null);
  const stopTimerRef = useRef<number | null>(null);
  const extractingRef = useRef(false);

  // Holistic 초기화 (마운트 시 한 번)
  useEffect(() => {
    let mounted = true;

    const init = async () => {
      try {
        const holistic = new window.Holistic({
          locateFile: (file) => `${MEDIAPIPE_BASE_PATH}/${file}`,
        });

        holistic.setOptions({
          modelComplexity: 1,
          smoothLandmarks: true,
          enableSegmentation: false,
          refineFaceLandmarks: false,
          minDetectionConfidence: 0.5,
          minTrackingConfidence: 0.5,
        });

        holistic.onResults((results: Results) => {
          if (!extractingRef.current) return;
          const video = videoRef.current;
          if (!video) return;

          const frame: SignerFrame = {
            poseLandmarks: (results.poseLandmarks ?? []).map((p) => ({
              x: p.x,
              y: p.y,
              z: p.z,
              visibility: p.visibility ?? 0,
            })),
            leftHandLandmarks: (results.leftHandLandmarks ?? []).map((p) => ({
              x: p.x,
              y: p.y,
              z: p.z,
              visibility: 0,
            })),
            rightHandLandmarks: (results.rightHandLandmarks ?? []).map((p) => ({
              x: p.x,
              y: p.y,
              z: p.z,
              visibility: 0,
            })),
            faceLandmarks: (results.faceLandmarks ?? []).map((p) => ({
              x: p.x,
              y: p.y,
              z: p.z,
              visibility: 0,
            })),
            videoWidth: video.videoWidth,
            videoHeight: video.videoHeight,
          };

          framesRef.current.push(frame);
        });

        await holistic.initialize();

        if (mounted) {
          holisticRef.current = holistic;
          setIsReady(true);
        }
      } catch (err) {
        // raw 에러는 디버깅용으로 콘솔에만 — 사용자에게는 친화적 문구만 노출
        console.error('[useMediaPipeKeypoints] 초기화 실패:', err);
        if (mounted) {
          setErrorMessage('수어 인식 준비에 실패했습니다. 페이지를 새로고침해주세요.');
        }
      }
    };

    void init();

    return () => {
      mounted = false;
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      if (stopTimerRef.current !== null) {
        window.clearTimeout(stopTimerRef.current);
        stopTimerRef.current = null;
      }
      void holisticRef.current?.close();
      holisticRef.current = null;
    };
  }, [videoRef]);

  const tick = useCallback(async function tick() {
    if (!extractingRef.current) return;
    const video = videoRef.current;
    const holistic = holisticRef.current;

    if (video && holistic && video.readyState >= 2) {
      const now = performance.now();
      if (now - lastFrameTimeRef.current >= FRAME_INTERVAL_MS) {
        lastFrameTimeRef.current = now;
        try {
          await holistic.send({ image: video });
        } catch (err) {
          console.error('[useMediaPipeKeypoints] send 실패:', err);
        }
      }
    }

    if (extractingRef.current) {
      rafIdRef.current = requestAnimationFrame(() => {
        void tick();
      });
    }
  }, [videoRef]);

  const startExtraction = useCallback(
    (maxDurationSec?: number) => {
      if (!holisticRef.current) {
        console.warn('[useMediaPipeKeypoints] 아직 초기화 안 됨');
        return;
      }
      framesRef.current = [];
      lastFrameTimeRef.current = 0;
      extractingRef.current = true;
      setIsExtracting(true);

      rafIdRef.current = requestAnimationFrame(() => {
        void tick();
      });

      if (maxDurationSec && maxDurationSec > 0) {
        stopTimerRef.current = window.setTimeout(() => {
          extractingRef.current = false;
          setIsExtracting(false);
        }, maxDurationSec * 1000);
      }
    },
    [tick],
  );

  const stopExtraction = useCallback((): SignerFrame[] => {
    extractingRef.current = false;
    setIsExtracting(false);
    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
      rafIdRef.current = null;
    }
    if (stopTimerRef.current !== null) {
      window.clearTimeout(stopTimerRef.current);
      stopTimerRef.current = null;
    }
    return [...framesRef.current];
  }, []);

  const cancelExtraction = useCallback(() => {
    stopExtraction();
    framesRef.current = [];
  }, [stopExtraction]);

  return {
    isReady,
    isExtracting,
    errorMessage,
    startExtraction,
    stopExtraction,
    cancelExtraction,
  };
};
