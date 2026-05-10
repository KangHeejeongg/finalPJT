import { RouteProp, useRoute } from '@react-navigation/native';

import { ConfirmDialog } from '@/components/ConfirmDialog';
import { NetworkErrorToast } from '@/components/NetworkErrorToast';
import { FlowProvider } from '@/contexts/FlowProvider';
import { DevJumpPanel } from '@/dev/DevJumpPanel';
import { useFlow } from '@/hooks/useFlow';
import { useFlowSystemPolicy } from '@/hooks/useFlowSystemPolicy';
import { RootStackParamList } from '@/navigation/RootStack';

import { FlowSwitch } from './FlowSwitch';

type FlowRoute = RouteProp<RootStackParamList, 'Flow'>;

const FlowSystemBoundary = () => {
  const policy = useFlowSystemPolicy();
  if (!policy.dialogConfig) return null;
  return (
    <ConfirmDialog
      visible={policy.confirmVisible}
      title={policy.dialogConfig.title}
      message={policy.dialogConfig.message}
      tone={policy.dialogConfig.tone}
      confirmLabel="처음으로"
      cancelLabel="계속하기"
      onConfirm={policy.onConfirmAccept}
      onCancel={policy.onConfirmCancel}
    />
  );
};

const FlowNetworkErrorBoundary = () => {
  const { networkErrorMessage, setNetworkErrorMessage } = useFlow();
  return (
    <NetworkErrorToast
      visible={networkErrorMessage !== null}
      message={networkErrorMessage ?? ''}
      onDismiss={() => setNetworkErrorMessage(null)}
    />
  );
};

export const FlowContainer = () => {
  const route = useRoute<FlowRoute>();
  const { entry } = route.params;

  return (
    <FlowProvider entry={entry}>
      <FlowSwitch />
      <FlowSystemBoundary />
      <FlowNetworkErrorBoundary />
      {__DEV__ ? <DevJumpPanel /> : null}
    </FlowProvider>
  );
};
