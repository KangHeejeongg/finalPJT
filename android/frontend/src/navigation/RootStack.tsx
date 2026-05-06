import { createNativeStackNavigator } from '@react-navigation/native-stack';

import { DetailScreen } from '@/screens/DetailScreen';
import { HomeScreen } from '@/screens/HomeScreen';

export type RootStackParamList = {
  Home: undefined;
  Detail: undefined;
};

const Stack = createNativeStackNavigator<RootStackParamList>();

export function RootStack() {
  return (
    <Stack.Navigator initialRouteName="Home">
      <Stack.Screen name="Home" component={HomeScreen} />
      <Stack.Screen name="Detail" component={DetailScreen} />
    </Stack.Navigator>
  );
}
