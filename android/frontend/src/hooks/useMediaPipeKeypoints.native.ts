// Native(iOS/Android) 빌드용 stub.
// 기존 useMediaPipeKeypoints.ts는 jetson(web)에서 쓰던 `@mediapipe/tasks-vision`
// (web SDK, ESM dynamic import + wasm) 그대로라 Metro/Hermes에서 bundle 단계에서 깨짐.
// react_native_mediapipe_guide.md §3 escalation (A1 react-native-vision-camera + JSI
// 또는 B 백엔드 추출) 채택 전까지는 stub로 우회해 다른 화면(청인 등) bundle 차단 해소.
//
// Metro의 platform-specific extension resolver가 native 빌드 시 .native.ts를 우선 선택,
// 같은 디렉터리의 useMediaPipeKeypoints.ts는 web 빌드에서만 사용됨.
// 시그니처는 web 변형과 동일 — caller(SignerInputScreen) 코드 변경 X.
import type { CameraView } from 'expo-camera';
import type { MutableRefObject, RefObject } from 'react';
import { useRef } from 'react';

import type { SignerFrame } from '@/lib/api/types';

type UseMediaPipeResult = {
  isReady: boolean;
  isDetecting: boolean;
  isExtracting: boolean;
  errorMessage: string | null;
  startDetection: () => void;
  stopDetection: () => void;
  startExtraction: (maxDurationSec?: number) => void;
  stopExtraction: () => SignerFrame[];
  cancelExtraction: () => void;
  latestFrameRef: MutableRefObject<SignerFrame | null>;
  framesCountRef: MutableRefObject<number>;
};

export const useMediaPipeKeypoints = (
  _cameraRef: RefObject<CameraView | null>,
): UseMediaPipeResult => {
  const latestFrameRef = useRef<SignerFrame | null>(null);
  const framesCountRef = useRef(0);

  return {
    isReady: false,
    isDetecting: false,
    isExtracting: false,
    errorMessage: null,
    startDetection: () => {},
    stopDetection: () => {},
    startExtraction: () => {},
    stopExtraction: () => [],
    cancelExtraction: () => {},
    latestFrameRef,
    framesCountRef,
  };
};

export const debugLogFrames = (_frames: readonly SignerFrame[]): void => {
  // no-op (native stub)
};
