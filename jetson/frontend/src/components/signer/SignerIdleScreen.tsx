import { useEffect } from 'react';

import { useCamera } from '../../hooks/useCamera';
import type { SignerDispatch } from '../../hooks/useSignerFlow';
import { ErrorInline } from '../feedback/ErrorInline';

type Props = { dispatch: SignerDispatch };

const idleBackground =
  'radial-gradient(ellipse 70% 60% at 20% 15%, rgba(245, 174, 188, 0.22) 0%, transparent 60%), ' +
  'radial-gradient(ellipse 60% 50% at 85% 90%, rgba(245, 174, 188, 0.16) 0%, transparent 65%), ' +
  'var(--color-surface-page)';

export const SignerIdleScreen = ({ dispatch }: Props) => {
  const { status, errorMessage, requestStream } = useCamera();

  // Idle 진입 시 카메라 권한 미리 요청
  useEffect(() => {
    void requestStream();
  }, [requestStream]);

  const cameraReady = status === 'ready';

  return (
    <div
      className="relative flex h-full flex-col items-center justify-center gap-6 px-8 pt-14 pb-8"
      style={{ background: idleBackground }}
    >
      {errorMessage && (
        <div className="absolute top-4 right-4 left-4">
          <ErrorInline>{errorMessage}</ErrorInline>
        </div>
      )}

      <div className="flex flex-col items-center gap-1.5 text-center">
        <div className="mb-1 text-3xl leading-none">👋</div>
        <div className="text-text-primary text-xl font-semibold tracking-[-0.015em]">
          반갑습니다
        </div>
        <div className="text-text-secondary text-base leading-relaxed">
          수어로 편하게 말씀해주세요
        </div>
      </div>

      <button
        type="button"
        onClick={() => dispatch({ type: 'START_RECORDING' })}
        disabled={!cameraReady}
        className="bg-signer-action text-signer-action-fg rounded-2xl px-9 py-4 text-xl font-semibold shadow-[0_6px_14px_rgba(245,174,188,0.4)] transition-transform active:scale-[0.98] disabled:opacity-50"
        style={{ minWidth: '60%' }}
      >
        수어 시작하기
      </button>
    </div>
  );
};
