import AsyncStorage from '@react-native-async-storage/async-storage';
import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { HapticToggle } from '@/components/HapticToggle';
import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { useHaptic } from '@/hooks/useHaptic';
import {
  colors,
  fontFamily,
  fontSize,
  fontWeight,
  lineHeight,
  radius,
  spacing,
} from '@/lib/theme';
import { RootStackParamList } from '@/navigation/RootStack';

const HAPTIC_INTRO_KEY = '@app/haptic_intro_shown';

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Main'>;

export const MainScreen = () => {
  const navigation = useNavigation<Navigation>();
  const haptic = useHaptic();
  const [showIntro, setShowIntro] = useState(false);

  useEffect(() => {
    AsyncStorage.getItem(HAPTIC_INTRO_KEY).then((seen) => {
      if (seen == null) setShowIntro(true);
    });
  }, []);

  const dismissIntro = () => {
    setShowIntro(false);
    AsyncStorage.setItem(HAPTIC_INTRO_KEY, 'true');
  };

  const startHearing = () => {
    haptic.medium();
    navigation.navigate('Flow', { entry: 'hearing' });
  };

  const startSigner = () => {
    haptic.medium();
    navigation.navigate('Flow', { entry: 'signer' });
  };

  return (
    <PageLayout
      header={<Text style={styles.appName}>오손도손</Text>}
      footer={
        <View style={styles.footer}>
          {showIntro && (
            <View style={styles.intro}>
              <Text style={styles.introText}>
                진동 알림이 켜져 있어요. 끄려면 아래 토글을 누르세요.
              </Text>
              <Pressable
                onPress={dismissIntro}
                hitSlop={8}
                accessibilityRole="button"
                accessibilityLabel="안내 닫기"
              >
                <Text style={styles.introClose}>✕</Text>
              </Pressable>
            </View>
          )}
          <HapticToggle />
        </View>
      }
    >
      <View style={styles.body}>
        <View style={styles.heroArea}>
          <Text style={styles.hero}>{'어떤 역할로\n대화를 시작할까요?'}</Text>
        </View>
        <View style={styles.actions}>
          <PrimaryButton
            label="말하면서 대화"
            variant="hearing"
            size="xl"
            onPress={startHearing}
          />
          <PrimaryButton
            label="수어로 대화"
            variant="signer"
            size="xl"
            onPress={startSigner}
          />
        </View>
      </View>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  appName: {
    paddingTop: spacing[2],
    fontFamily: fontFamily.pretendardSemibold,
    fontWeight: fontWeight.semibold,
    fontSize: fontSize.lg,
    color: colors.text.secondary,
  },
  body: {
    flex: 1,
    justifyContent: 'center',
    gap: spacing[10],
  },
  heroArea: {
    alignItems: 'flex-start',
  },
  hero: {
    fontFamily: fontFamily.pretendardBold,
    fontWeight: fontWeight.bold,
    fontSize: fontSize['4xl'],
    lineHeight: lineHeight['4xl'],
    color: colors.text.primary,
  },
  actions: {
    gap: spacing[3],
  },
  footer: {
    gap: spacing[2],
  },
  intro: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing[2],
    backgroundColor: colors.border.light,
    borderRadius: radius.md,
    paddingVertical: spacing[3],
    paddingHorizontal: spacing[4],
  },
  introText: {
    flex: 1,
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.sm,
    color: colors.text.secondary,
    lineHeight: lineHeight.sm,
  },
  introClose: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.lg,
    color: colors.text.secondary,
  },
});
