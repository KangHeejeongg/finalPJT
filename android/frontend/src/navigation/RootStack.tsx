import { createNativeStackNavigator } from '@react-navigation/native-stack';

import { MainScreen } from '@/screens/MainScreen';
import { PermissionScreen } from '@/screens/PermissionScreen';
import { SplashScreen } from '@/screens/SplashScreen';

export type RootStackParamList = {
  Splash: undefined;
  Permission: undefined;
  Main: undefined;
};

const Stack = createNativeStackNavigator<RootStackParamList>();

export const RootStack = () => (
  <Stack.Navigator
    initialRouteName="Splash"
    screenOptions={{ headerShown: false }}
  >
    <Stack.Screen name="Splash" component={SplashScreen} />
    <Stack.Screen name="Permission" component={PermissionScreen} />
    <Stack.Screen name="Main" component={MainScreen} />
  </Stack.Navigator>
);
