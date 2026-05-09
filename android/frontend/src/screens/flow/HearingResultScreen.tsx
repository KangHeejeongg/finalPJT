import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { RoleHeader } from '@/components/RoleHeader';
import { fetchMockSignToSpeech } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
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

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Flow'>;

export const HearingResultScreen = () => {
  const navigation = useNavigation<Navigation>();
  const { dispatch, lastSignToSpeech, setLastSignToSpeech } = useFlow();
  const haptic = useHaptic();

  useEffect(() => {
    if (lastSignToSpeech) return;
    if (!__DEV__) return;
    let cancelled = false;
    fetchMockSignToSpeech(0).then((r) => {
      if (cancelled) return;
      setLastSignToSpeech(r);
    });
    return () => {
      cancelled = true;
    };
  }, [lastSignToSpeech, setLastSignToSpeech]);

  const handlePlay = () => {
    haptic.medium();
    // 실제 재생은 Stage 5-3 (expo-audio AudioPlayer)에서 audio_url 연결
  };

  const handleHome = () => {
    navigation.replace('Main');
  };

  const handleNext = () => {
    haptic.medium();
    dispatch({ type: 'NEXT_TURN' });
  };

  return (
    <PageLayout
      header={<RoleHeader role="hearing" />}
      footer={
        <View style={styles.footer}>
          <PrimaryButton
            label="처음으로"
            variant="secondary"
            size="md"
            onPress={handleHome}
          />
          <PrimaryButton label="다음" variant="hearing" size="lg" onPress={handleNext} />
        </View>
      }
    >
      <ScrollView contentContainerStyle={styles.body}>
        <Text style={styles.label}>상대가 보낸 내용</Text>
        <Text style={styles.korean}>{lastSignToSpeech?.korean ?? ''}</Text>
        <Pressable
          onPress={handlePlay}
          accessibilityRole="button"
          accessibilityLabel="음성 다시 듣기"
          style={({ pressed }) => [styles.playRow, pressed && styles.playRowPressed]}
        >
          <View style={styles.playIcon}>
            <Text style={styles.playGlyph}>▶</Text>
          </View>
          <Text style={styles.playLabel}>음성 다시 듣기</Text>
        </Pressable>
      </ScrollView>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  body: {
    flexGrow: 1,
    gap: spacing[6],
    paddingTop: spacing[4],
  },
  label: {
    fontFamily: fontFamily.pretendardMedium,
    fontWeight: fontWeight.medium,
    fontSize: fontSize.base,
    color: colors.text.secondary,
  },
  korean: {
    fontFamily: fontFamily.pretendardBold,
    fontWeight: fontWeight.bold,
    fontSize: fontSize['3xl'],
    lineHeight: lineHeight['3xl'],
    color: colors.text.primary,
  },
  playRow: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing[3],
    paddingVertical: spacing[3],
    paddingHorizontal: spacing[4],
    borderRadius: radius.full,
    backgroundColor: colors.hearing.bg,
    borderWidth: 1,
    borderColor: colors.hearing.border,
  },
  playRowPressed: {
    backgroundColor: colors.hearing.border,
    transform: [{ scale: 0.98 }],
  },
  playIcon: {
    width: 36,
    height: 36,
    borderRadius: radius.full,
    backgroundColor: colors.hearing.action,
    alignItems: 'center',
    justifyContent: 'center',
  },
  playGlyph: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.base,
    color: colors.text.primary,
    marginLeft: 2,
  },
  playLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontWeight: fontWeight.semibold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
  },
  footer: {
    gap: spacing[3],
  },
});
