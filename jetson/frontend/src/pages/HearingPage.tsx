import { HearingDemoPanel } from '../components/hearing/HearingDemoPanel';
import { HearingScreenSwitch } from '../components/hearing/HearingScreenSwitch';
import { StateBadge } from '../components/hearing/StateBadge';
import { TtsToggle } from '../components/hearing/TtsToggle';
import { DeviceFrame } from '../components/layout/DeviceFrame';
import { PageLayout } from '../components/layout/PageLayout';
import { StatusBar } from '../components/layout/StatusBar';
import { HearingProvider } from '../contexts/HearingProvider';
import { useHearingFlow } from '../hooks/useHearingFlow';

export const HearingPage = () => {
  const { state, dispatch } = useHearingFlow();

  return (
    <DeviceFrame>
      <HearingProvider>
        <PageLayout
          header={<StatusBar left={<StateBadge state={state} />} right={<TtsToggle />} />}
          footer={<HearingDemoPanel state={state} dispatch={dispatch} />}
        >
          <HearingScreenSwitch state={state} dispatch={dispatch} />
        </PageLayout>
      </HearingProvider>
    </DeviceFrame>
  );
};
