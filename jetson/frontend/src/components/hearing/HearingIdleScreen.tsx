import type { HearingDispatch } from '../../hooks/useHearingFlow';
import { StatusChip } from '../feedback/StatusChip';

type HearingIdleScreenProps = {
  dispatch: HearingDispatch;
};

const idleBackground =
  'radial-gradient(ellipse 70% 60% at 20% 15%, rgba(181, 174, 229, 0.22) 0%, transparent 60%), ' +
  'radial-gradient(ellipse 60% 50% at 85% 90%, rgba(181, 174, 229, 0.16) 0%, transparent 65%), ' +
  'var(--color-surface-page)';

export const HearingIdleScreen = ({ dispatch }: HearingIdleScreenProps) => {
  return (
    <div
      className="relative flex h-full flex-col items-center justify-center gap-6 px-8 pt-14 pb-8"
      style={{ background: idleBackground }}
    >
      <div className="absolute top-3.5 left-1/2 z-10 flex -translate-x-1/2 gap-1.5">
        <StatusChip>마이크 정상</StatusChip>
        <StatusChip>네트워크 안정</StatusChip>
      </div>

      <div className="flex flex-col items-center gap-1.5 text-center">
        <div className="mb-1 text-3xl leading-none">👋</div>
        <div className="text-text-primary text-xl font-semibold tracking-[-0.015em]">
          반갑습니다
        </div>
        <div className="text-text-secondary text-base leading-relaxed">
          고객과의 대화, 편하게 시작해보세요
        </div>
      </div>

      <button
        type="button"
        onClick={() => dispatch({ type: 'START_RECORDING' })}
        className="bg-hearing-action text-hearing-action-fg min-w-[60%] rounded-2xl px-9 py-4 text-xl font-semibold shadow-[0_6px_14px_rgba(181,174,229,0.4)] transition-transform active:scale-[0.98]"
      >
        🎤 음성 입력 시작
      </button>
    </div>
  );
};
