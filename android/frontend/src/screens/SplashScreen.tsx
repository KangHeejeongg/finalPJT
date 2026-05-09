import AsyncStorage from '@react-native-async-storage/async-storage';
import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { colors, fontFamily, fontSize, fontWeight } from '@/lib/theme';
import { PERMISSIONS_SEEN_KEY } from '@/navigation/permissionsFlag';
import { RootStackParamList } from '@/navigation/RootStack';

const SPLASH_DURATION_MS = 1000;

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Splash'>;

export const SplashScreen = () => {
  const navigation = useNavigation<Navigation>();

  useEffect(() => {
    let cancelled = false;

    const start = Date.now();
    AsyncStorage.getItem(PERMISSIONS_SEEN_KEY).then((seen) => {
      if (cancelled) return;
      const elapsed = Date.now() - start;
      const remaining = Math.max(0, SPLASH_DURATION_MS - elapsed);
      setTimeout(() => {
        if (cancelled) return;
        navigation.replace(seen === 'true' ? 'Main' : 'Permission');
      }, remaining);
    });

    return () => {
      cancelled = true;
    };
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
    fontFamily: fontFamily.pretendardBold,
    fontWeight: fontWeight.bold,
    fontSize: fontSize['4xl'],
    color: colors.text.primary,
  },
});
