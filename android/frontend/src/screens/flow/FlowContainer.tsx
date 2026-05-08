import { RouteProp, useRoute } from '@react-navigation/native';

import { FlowProvider } from '@/contexts/FlowProvider';
import { RootStackParamList } from '@/navigation/RootStack';

import { FlowSwitch } from './FlowSwitch';

type FlowRoute = RouteProp<RootStackParamList, 'Flow'>;

export const FlowContainer = () => {
  const route = useRoute<FlowRoute>();
  const { entry } = route.params;

  return (
    <FlowProvider entry={entry}>
      <FlowSwitch />
    </FlowProvider>
  );
};
