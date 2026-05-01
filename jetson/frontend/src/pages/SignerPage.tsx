import { ErrorInline } from '../components/feedback/ErrorInline';
import { PeerStatusBadge } from '../components/feedback/PeerStatusBadge';
import { DeviceFrame } from '../components/layout/DeviceFrame';
import { PageLayout } from '../components/layout/PageLayout';
import { StatusBar } from '../components/layout/StatusBar';
import { SignerDemoPanel } from '../components/signer/SignerDemoPanel';
import { SignerScreenSwitch } from '../components/signer/SignerScreenSwitch';
import { SignerStateBadge } from '../components/signer/SignerStateBadge';
import { SignerProvider } from '../contexts/SignerProvider';
import { SignerSessionProvider } from '../contexts/SignerSessionProvider';
import { useSignerSession } from '../hooks/useSignerSession';

const SignerPageContent = () => {
  const { state, dispatch, peerConnected, errorMessage, clearError } = useSignerSession();

  return (
    <PageLayout
      header={
        <StatusBar
          left={<SignerStateBadge state={state} />}
          right={<PeerStatusBadge peerConnected={peerConnected} peerLabel="직원" />}
          tone="signer"
        />
      }
      notification={
        errorMessage ? <ErrorInline onDismiss={clearError}>{errorMessage}</ErrorInline> : null
      }
      footer={<SignerDemoPanel state={state} dispatch={dispatch} />}
    >
      <SignerScreenSwitch state={state} dispatch={dispatch} />
    </PageLayout>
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
