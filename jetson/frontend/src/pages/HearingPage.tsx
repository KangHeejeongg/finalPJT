import { ErrorInline } from '../components/feedback/ErrorInline';
import { PeerStatusBadge } from '../components/feedback/PeerStatusBadge';
import { HearingDemoPanel } from '../components/hearing/HearingDemoPanel';
import { HearingScreenSwitch } from '../components/hearing/HearingScreenSwitch';
import { StateBadge } from '../components/hearing/StateBadge';
import { TtsToggle } from '../components/hearing/TtsToggle';
import { DeviceFrame } from '../components/layout/DeviceFrame';
import { PageLayout } from '../components/layout/PageLayout';
import { StatusBar } from '../components/layout/StatusBar';
import { HearingProvider } from '../contexts/HearingProvider';
import { HearingSessionProvider } from '../contexts/HearingSessionProvider';
import { useHearingSession } from '../hooks/useHearingSession';

// SessionProvider 내부에서만 useHearingSession 호출 가능 — 별도 컴포넌트로 분리
const HearingPageContent = () => {
  const { state, dispatch, peerConnected, errorMessage, clearError } = useHearingSession();

  return (
    <PageLayout
      header={
        <StatusBar
          left={<StateBadge state={state} />}
          right={
            <>
              <PeerStatusBadge peerConnected={peerConnected} peerLabel="고객" />
              <TtsToggle />
            </>
          }
        />
      }
      notification={
        errorMessage ? <ErrorInline onDismiss={clearError}>{errorMessage}</ErrorInline> : null
      }
      footer={<HearingDemoPanel state={state} dispatch={dispatch} />}
    >
      <HearingScreenSwitch state={state} dispatch={dispatch} />
    </PageLayout>
  );
};

export const HearingPage = () => {
  return (
    <DeviceFrame>
      <HearingProvider>
        <HearingSessionProvider>
          <HearingPageContent />
        </HearingSessionProvider>
      </HearingProvider>
    </DeviceFrame>
  );
};
