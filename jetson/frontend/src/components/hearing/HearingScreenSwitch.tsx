import type { HearingDispatch, HearingState } from '../../hooks/useHearingFlow';
import { HearingDeliveredScreen } from './HearingDeliveredScreen';
import { HearingIdleScreen } from './HearingIdleScreen';
import { HearingLoadingScreen } from './HearingLoadingScreen';
import { HearingSpeakingScreen } from './HearingSpeakingScreen';

type HearingScreenSwitchProps = {
  state: HearingState;
  dispatch: HearingDispatch;
};

const Placeholder = ({ name }: { name: string }) => (
  <div className="text-text-muted flex h-full items-center justify-center">
    <span className="text-sm">[{name}] 화면 — 미구현</span>
  </div>
);

export const HearingScreenSwitch = ({ state, dispatch }: HearingScreenSwitchProps) => {
  switch (state) {
    case 'idle':
      return <HearingIdleScreen dispatch={dispatch} />;
    case 'speaking':
      return <HearingSpeakingScreen dispatch={dispatch} />;
    case 'loading':
      return <HearingLoadingScreen dispatch={dispatch} />;
    case 'delivered':
      return <HearingDeliveredScreen dispatch={dispatch} />;
    case 'result':
      return <Placeholder name="h_signer_result" />;
  }
};
