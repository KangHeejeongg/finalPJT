import { createNativeStackNavigator } from '@react-navigation/native-stack';

import { MainScreen } from '@/screens/MainScreen';
import { SplashScreen } from '@/screens/SplashScreen';

export type RootStackParamList = {
  Splash: undefined;
  Main: undefined;
};

const Stack = createNativeStackNavigator<RootStackParamList>();

export const RootStack = () => (
  <Stack.Navigator
    initialRouteName="Splash"
    screenOptions={{ headerShown: false }}
  >
    <Stack.Screen name="Splash" component={SplashScreen} />
    <Stack.Screen name="Main" component={MainScreen} />
  </Stack.Navigator>
);
