import { ConnectionStatusBanner } from '../components/feedback/ConnectionStatusBanner';
import { ErrorInline } from '../components/feedback/ErrorInline';
import { PeerStatusBadge } from '../components/feedback/PeerStatusBadge';
import { RecognitionErrorModal } from '../components/feedback/RecognitionErrorModal';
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
  const {
    state,
    dispatch,
    readyState,
    peerConnected,
    errorMessage,
    clearError,
    recognitionError,
    clearRecognitionError,
    timeoutError,
    clearTimeoutError,
  } = useHearingSession();

  const handleRecognitionRetry = () => {
    clearRecognitionError();
    dispatch({ type: 'START_RECORDING' });
  };

  const handleTimeoutRetry = () => {
    clearTimeoutError();
    dispatch({ type: 'START_RECORDING' });
  };

  const showConnectionBanner = readyState !== 'open';
  const showErrorInline = !!errorMessage;
  const notification =
    showConnectionBanner || showErrorInline ? (
      <div className="flex flex-col gap-2">
        {showConnectionBanner && <ConnectionStatusBanner readyState={readyState} />}
        {showErrorInline && <ErrorInline onDismiss={clearError}>{errorMessage}</ErrorInline>}
      </div>
    ) : null;

  return (
    <div className="relative h-full w-full">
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
        notification={notification}
        footer={<HearingDemoPanel state={state} dispatch={dispatch} />}
      >
        <HearingScreenSwitch state={state} dispatch={dispatch} />
      </PageLayout>

      {timeoutError ? (
        <RecognitionErrorModal
          title="응답이 늦어지고 있어요."
          description={'잠시 후 다시 시도해 주세요.'}
          tone="hearing"
          onConfirm={handleTimeoutRetry}
        />
      ) : recognitionError ? (
        <RecognitionErrorModal
          title="음성을 인식하지 못했어요."
          description={'주변 소음을 줄이고\n마이크 가까이에서 다시 말씀해주세요.'}
          tone="hearing"
          onConfirm={handleRecognitionRetry}
        />
      ) : null}
    </div>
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
