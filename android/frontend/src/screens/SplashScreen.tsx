import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { getRecordingPermissionsAsync } from 'expo-audio';
import { Camera } from 'expo-camera';
import { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { colors, fontFamily, fontSize } from '@/lib/theme';
import { RootStackParamList } from '@/navigation/RootStack';

const SPLASH_DURATION_MS = 1000;

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Splash'>;

export const SplashScreen = () => {
  const navigation = useNavigation<Navigation>();

  useEffect(() => {
    let cancelled = false;
    const start = Date.now();

    Promise.all([
      getRecordingPermissionsAsync(),
      Camera.getCameraPermissionsAsync(),
    ]).then(([mic, cam]) => {
      if (cancelled) return;
      const elapsed = Date.now() - start;
      const remaining = Math.max(0, SPLASH_DURATION_MS - elapsed);
      const allGranted = mic.granted && cam.granted;
      setTimeout(() => {
        if (cancelled) return;
        navigation.replace(allGranted ? 'Main' : 'Permission');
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
    fontSize: fontSize['4xl'],
    color: colors.text.primary,
  },
});
