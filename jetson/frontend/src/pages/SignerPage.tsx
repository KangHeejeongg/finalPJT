import { DeviceFrame } from '../components/layout/DeviceFrame';
import { PageLayout } from '../components/layout/PageLayout';
import { StatusBar } from '../components/layout/StatusBar';
import { SignerDemoPanel } from '../components/signer/SignerDemoPanel';
import { SignerScreenSwitch } from '../components/signer/SignerScreenSwitch';
import { SignerStateBadge } from '../components/signer/SignerStateBadge';
import { useSignerFlow } from '../hooks/useSignerFlow';

export const SignerPage = () => {
  const { state, dispatch } = useSignerFlow();

  return (
    <DeviceFrame>
      <PageLayout
        header={<StatusBar left={<SignerStateBadge state={state} />} tone="signer" />}
        footer={<SignerDemoPanel state={state} dispatch={dispatch} />}
      >
        <SignerScreenSwitch state={state} dispatch={dispatch} />
      </PageLayout>
    </DeviceFrame>
  );
};
