import { RouteProp, useRoute } from '@react-navigation/native';

import { ConfirmDialog } from '@/components/ConfirmDialog';
import { FlowProvider } from '@/contexts/FlowProvider';
import { DevJumpPanel } from '@/dev/DevJumpPanel';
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

export const FlowContainer = () => {
  const route = useRoute<FlowRoute>();
  const { entry } = route.params;

  return (
    <FlowProvider entry={entry}>
      <FlowSwitch />
      <FlowSystemBoundary />
      {__DEV__ ? <DevJumpPanel /> : null}
    </FlowProvider>
  );
};
