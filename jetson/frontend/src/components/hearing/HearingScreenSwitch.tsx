import type {
  HearingDispatch,
  HearingState,
} from '../../hooks/useHearingFlow';
import { HearingIdleScreen } from './HearingIdleScreen';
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

export const HearingScreenSwitch = ({
  state,
  dispatch,
}: HearingScreenSwitchProps) => {
  switch (state) {
    case 'idle':
      return <HearingIdleScreen dispatch={dispatch} />;
    case 'speaking':
      return <HearingSpeakingScreen dispatch={dispatch} />;
    case 'loading':
      return <Placeholder name="h_loading" />;
    case 'delivered':
      return <Placeholder name="h_delivered" />;
    case 'result':
      return <Placeholder name="h_signer_result" />;
  }
};
