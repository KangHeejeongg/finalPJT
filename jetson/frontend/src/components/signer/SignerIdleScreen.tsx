import { Hand } from 'lucide-react';
import { useEffect } from 'react';

import { useCamera } from '../../hooks/useCamera';
import type { SignerDispatch } from '../../hooks/useSignerFlow';
import { ErrorInline } from '../feedback/ErrorInline';

type Props = { dispatch: SignerDispatch };

export const SignerIdleScreen = ({ dispatch }: Props) => {
  const { status, errorMessage, requestStream } = useCamera();

  // Idle 진입 시 카메라 권한 미리 요청
  useEffect(() => {
    void requestStream();
  }, [requestStream]);

  const cameraReady = status === 'ready';

  return (
    <div className="relative flex h-full flex-col items-center justify-center gap-8 px-8 pt-10 pb-8">
      {errorMessage && (
        <div className="absolute top-4 right-4 left-4">
          <ErrorInline>{errorMessage}</ErrorInline>
        </div>
      )}

      <div className="flex flex-col items-center gap-6 text-center">
        <div className="bg-signer-bg flex size-[88px] items-center justify-center rounded-full shadow-[0_8px_24px_rgba(245,174,188,0.35)]">
          <Hand
            size={40}
            strokeWidth={1.8}
            className="text-signer-action-hover"
            aria-hidden="true"
          />
        </div>

        <div className="flex flex-col gap-3">
          <h1 className="text-text-primary text-3xl leading-tight font-bold tracking-[-0.02em] whitespace-pre-line">
            {'수어로\n대화를 시작해보세요'}
          </h1>
          <p className="text-text-secondary text-base leading-relaxed">
            버튼을 누르고 천천히 표현해주세요
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={() => dispatch({ type: 'START_RECORDING' })}
        disabled={!cameraReady}
        className="bg-signer-action text-signer-action-fg min-w-[60%] rounded-2xl px-9 py-4 text-xl font-semibold shadow-[0_6px_14px_rgba(245,174,188,0.4)] transition-transform active:scale-[0.98] disabled:opacity-50"
      >
        수어 시작하기
      </button>
    </div>
  );
};
