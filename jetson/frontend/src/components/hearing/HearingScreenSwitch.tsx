import type { HearingState } from '../../hooks/useHearingFlow';

type HearingScreenSwitchProps = {
  state: HearingState;
};

// Todo: 일단 placeholder만 구현하고, 화면 컴포넌트로 추후 교체 예정
const Placeholder = ({ name }: { name: string }) => (
  <div className="text-text-muted flex h-full items-center justify-center">
    <span className="text-sm">[{name}] 화면 — 미구현</span>
  </div>
);

export const HearingScreenSwitch = ({ state }: HearingScreenSwitchProps) => {
  switch (state) {
    case 'idle':
      return <Placeholder name="h_idle" />;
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
