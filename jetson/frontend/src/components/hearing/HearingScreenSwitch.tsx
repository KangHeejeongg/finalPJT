import type {
  HearingDispatch,
  HearingState,
} from '../../hooks/useHearingFlow';
import { HearingIdleScreen } from './HearingIdleScreen';

type HearingScreenSwitchProps = {
  state: HearingState;
  dispatch: HearingDispatch;
};

// Todo: 나머지 placeholder도 후속 티켓에서 실제 화면 컴포넌트로 교체 예정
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
      return <Placeholder name="h_speaking" />;
    case 'loading':
      return <Placeholder name="h_loading" />;
    case 'delivered':
      return <Placeholder name="h_delivered" />;
    case 'result':
      return <Placeholder name="h_signer_result" />;
  }
};
