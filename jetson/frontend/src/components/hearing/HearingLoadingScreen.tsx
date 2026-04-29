import type { HearingDispatch } from '@/hooks/useHearingFlow';

import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';

type HearingLoadingScreenProps = {
  dispatch: HearingDispatch;
};

export const HearingLoadingScreen = ({ dispatch }: HearingLoadingScreenProps) => {
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-1 flex-col items-center justify-center gap-2.5 px-4 py-6 text-center">
        <div className="border-hearing-bg border-t-hearing-action size-[32px] animate-spin rounded-full border-[3px]" />
        <div className="text-text-primary text-base font-semibold">고객에게 전달 중입니다</div>
        <div className="text-text-muted text-sm leading-relaxed">
          수어 아바타로 변환하여 보내고 있어요...
        </div>
      </div>

      <ActionBar layout="split">
        <ActionButton
          variant="neutral"
          className="w-full"
          onClick={() => dispatch({ type: 'CANCEL' })}
        >
          취소
        </ActionButton>
        <ActionButton
          variant="hearing"
          className="w-full"
          onClick={() => dispatch({ type: 'DELIVERED' })}
        >
          전달 완료 →
        </ActionButton>
      </ActionBar>
    </div>
  );
};
