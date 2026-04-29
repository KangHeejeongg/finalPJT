import type { SignerDispatch } from '../../hooks/useSignerFlow';
import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { SignerAvatarStage } from './SignerAvatarStage';

type Props = { dispatch: SignerDispatch };

export const SignerDeliveredScreen = ({ dispatch }: Props) => (
  <div className="flex h-full flex-col">
    <div className="flex-1 overflow-hidden">
      <SignerAvatarStage>
        <div className="text-text-muted flex flex-col items-center gap-3">
          <div className="border-signer-border bg-surface-screen flex h-56 w-40 items-center justify-center rounded-lg border-2 border-dashed">
            <span className="text-4xl">🧍</span>
          </div>
          <span className="text-xs tracking-wider uppercase">답변 대기 중</span>
        </div>
      </SignerAvatarStage>
    </div>

    <div className="border-border-light bg-surface-page flex flex-shrink-0 flex-col gap-1 border-t px-4 py-2.5">
      <div className="text-text-primary flex items-center gap-1.5 text-base">
        <div className="rounded-pill bg-signer-action flex size-3.5 flex-shrink-0 items-center justify-center">
          <svg width="7" height="7" viewBox="0 0 8 8" fill="none" aria-hidden="true">
            <path
              d="M1.5 4l2 2 3-3"
              stroke="white"
              strokeWidth="1.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </div>
        직원에게 전달되었습니다
      </div>
      <div className="text-text-muted text-sm">직원 답변을 기다리는 중...</div>
    </div>

    <ActionBar layout="single">
      <ActionButton
        variant="neutral"
        className="w-full"
        onClick={() => dispatch({ type: 'RESET' })}
      >
        처음으로
      </ActionButton>
    </ActionBar>
  </div>
);
