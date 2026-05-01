import { useEffect, useState } from 'react';

  import { useCamera } from '../../hooks/useCamera';
  import { useMediaPipeKeypoints } from '../../hooks/useMediaPipeKeypoints';
  import type { SignerDispatch } from '../../hooks/useSignerFlow';
  import { useSignerSession } from '../../hooks/useSignerSession';
  import { ActionBar } from '../action/ActionBar';
  import { ActionButton } from '../action/ActionButton';
  import { ErrorInline } from '../feedback/ErrorInline';
  import { SignerGuideFrame } from './SignerGuideFrame';

  type Props = { dispatch: SignerDispatch };

  const SIGNER_MAX_DURATION_SEC = 30;

  const formatTime = (total: number) => {
    const m = String(Math.floor(total / 60)).padStart(2, '0');
    const s = String(total % 60).padStart(2, '0');
    return `${m}:${s}`;
  };

  export const SignerRecordingScreen = ({ dispatch }: Props) => {
    const { sendKeypoints } = useSignerSession();
    const { status, errorMessage: cameraError, videoRef, requestStream } = useCamera();
    const mp = useMediaPipeKeypoints(videoRef);
    const [seconds, setSeconds] = useState(0);
    const [isSubmitting, setIsSubmitting] = useState(false);

    // 카메라 + 추출 시작
    useEffect(() => {
      const start = async () => {
        const stream = await requestStream();
        if (!stream) return;
      };
      void start();
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    useEffect(() => {
      if (status === 'ready' && mp.isReady && !mp.isExtracting) {
        mp.startExtraction(SIGNER_MAX_DURATION_SEC);
      }
      // 언마운트 시 추출 취소
      return () => {
        mp.cancelExtraction();
      };
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [status, mp.isReady]);

    // 타이머
    useEffect(() => {
      const id = setInterval(() => setSeconds((s) => s + 1), 1000);
      return () => clearInterval(id);
    }, []);

    const handleStop = () => {
      if (isSubmitting) return;
      setIsSubmitting(true);
      const frames = mp.stopExtraction();
      if (frames.length === 0) {
        setIsSubmitting(false);
        return;
      }
      sendKeypoints(frames);
      // sendKeypoints 내부에서 STOP_RECORDING dispatch까지 일어남
    };

    const handleCancel = () => {
      mp.cancelExtraction();
      dispatch({ type: 'CANCEL' });
    };

    const error = cameraError ?? mp.errorMessage;

    return (
      <div className="flex h-full flex-col">
        {error && (
          <div className="px-4 pt-2">
            <ErrorInline>{error}</ErrorInline>
          </div>
        )}

        <div className="relative flex flex-1 items-center justify-center overflow-hidden bg-[#1a1a18]">
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            className="absolute inset-0 h-full w-full object-cover"
          />

          <SignerGuideFrame />

          <div className="rounded-pill text-signer-border absolute top-3.5 left-1/2 z-10 -translate-x-1/2 bg-black/40 px-3 py-1 text-xs tracking-wider whitespace-nowrap">
            {!mp.isReady
              ? 'MediaPipe 초기화 중...'
              : status === 'ready'
              ? '수어 인식 중...'
              : '카메라 준비 중...'}
          </div>

          <div className="absolute top-2 right-2.5 z-10 flex items-center gap-1 rounded-md bg-black/60 px-2 py-0.5">
            <span className="rounded-pill size-1.5 bg-red-500" />
            <span className="text-xs tabular-nums text-[#f1efe8]">REC · {formatTime(seconds)}</span>
          </div>

          <div className="absolute bottom-4 left-1/2 z-10 -translate-x-1/2 rounded-md bg-black/60 px-4 py-1.5 whitespace-nowrap">
            <span className="text-sm text-[#f1efe8]">
              손과 얼굴을 가이드라인 안에 맞춰주세요
            </span>
          </div>
        </div>

        <ActionBar layout="split-1-2">
          <ActionButton
            variant="neutral"
            className="w-full"
            onClick={handleCancel}
            disabled={isSubmitting}
          >
            취소
          </ActionButton>
          <ActionButton
            variant="signer"
            className="w-full"
            onClick={handleStop}
            disabled={!mp.isExtracting || isSubmitting}
          >
            {isSubmitting ? '전송 중...' : '수어 완료 →'}
          </ActionButton>
        </ActionBar>
      </div>
    );
  };