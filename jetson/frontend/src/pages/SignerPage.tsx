import { ConnectionStatusBanner } from '../components/feedback/ConnectionStatusBanner';
import { ErrorInline } from '../components/feedback/ErrorInline';
import { PeerStatusBadge } from '../components/feedback/PeerStatusBadge';
import { RecognitionErrorModal } from '../components/feedback/RecognitionErrorModal';
import { DeviceFrame } from '../components/layout/DeviceFrame';
import { PageLayout } from '../components/layout/PageLayout';
import { StatusBar } from '../components/layout/StatusBar';
import { SignerDemoPanel } from '../components/signer/SignerDemoPanel';
import { SignerScreenSwitch } from '../components/signer/SignerScreenSwitch';
import { SignerStateBadge } from '../components/signer/SignerStateBadge';
import { SignerProvider } from '../contexts/SignerProvider';
import { SignerSessionProvider } from '../contexts/SignerSessionProvider';
import { useSignerSession } from '../hooks/useSignerSession';

// 페이지 전체에 깔리는 배경 — StatusBar 영역까지 동일한 코랄 톤으로 이어지게
const signerPageBackground =
  'radial-gradient(ellipse 70% 60% at 20% 15%, rgba(245, 174, 188, 0.22) 0%, transparent 60%), ' +
  'radial-gradient(ellipse 60% 50% at 85% 90%, rgba(245, 174, 188, 0.16) 0%, transparent 65%), ' +
  'var(--color-surface-page)';

const SignerPageContent = () => {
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
  } = useSignerSession();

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
    <div className="relative h-full w-full" style={{ background: signerPageBackground }}>
      <PageLayout
        header={
          <StatusBar
            left={<SignerStateBadge state={state} />}
            right={<PeerStatusBadge peerConnected={peerConnected} peerLabel="직원" />}
            tone="signer"
          />
        }
        notification={notification}
        footer={<SignerDemoPanel state={state} dispatch={dispatch} />}
      >
        <SignerScreenSwitch state={state} dispatch={dispatch} />
      </PageLayout>

      {timeoutError ? (
        <RecognitionErrorModal
          title="응답이 늦어지고 있어요."
          description={'잠시 후 다시 시도해 주세요.'}
          tone="signer"
          onConfirm={handleTimeoutRetry}
        />
      ) : recognitionError ? (
        <RecognitionErrorModal
          title="수어를 인식하지 못했어요."
          description={'화면 안에 상체가 잘 보이도록\n다시 시도해 주세요.'}
          tone="signer"
          onConfirm={handleRecognitionRetry}
        />
      ) : null}
    </div>
  );
};

export const SignerPage = () => {
  return (
    <DeviceFrame>
      <SignerProvider>
        <SignerSessionProvider>
          <SignerPageContent />
        </SignerSessionProvider>
      </SignerProvider>
    </DeviceFrame>
  );
};
