import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { colors, fontFamily, fontSize, fontWeight } from '@/lib/theme';
import { RootStackParamList } from '@/navigation/RootStack';

const SPLASH_DURATION_MS = 1000;

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Splash'>;

export const SplashScreen = () => {
  const navigation = useNavigation<Navigation>();

  useEffect(() => {
    const timer = setTimeout(() => {
      navigation.replace('Main');
    }, SPLASH_DURATION_MS);
    return () => clearTimeout(timer);
  }, [navigation]);

  return (
    <View style={styles.root}>
      <Text style={styles.brand}>오손도손</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  root: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.surface.page,
  },
  brand: {
    fontFamily: fontFamily.pretendard,
    fontWeight: fontWeight.bold,
    fontSize: fontSize['4xl'],
    color: colors.text.primary,
  },
});
