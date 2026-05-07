import { createNativeStackNavigator } from '@react-navigation/native-stack';

import { MainScreen } from '@/screens/MainScreen';

export type RootStackParamList = {
  Main: undefined;
};

const Stack = createNativeStackNavigator<RootStackParamList>();

export const RootStack = () => (
  <Stack.Navigator
    initialRouteName="Main"
    screenOptions={{ headerShown: false }}
  >
    <Stack.Screen name="Main" component={MainScreen} />
  </Stack.Navigator>
);
