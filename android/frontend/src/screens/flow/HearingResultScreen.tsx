import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useAudioPlayer } from 'expo-audio';
import { useEffect } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { RoleHeader } from '@/components/RoleHeader';
import { fetchMockSignToSpeech } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import { useHaptic } from '@/hooks/useHaptic';
import { absoluteAudioUrl } from '@/lib/api/translation';
import {
  colors,
  fontFamily,
  fontSize,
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

  const audioPath = lastSignToSpeech?.audio_url ?? null;
  const audioUri = audioPath ? absoluteAudioUrl(audioPath) : null;
  const player = useAudioPlayer(audioUri);

  // 진입(또는 audioUri 변경) 시 자동 1회 재생
  useEffect(() => {
    if (!audioUri) return;
    player.play();
  }, [audioUri, player]);

  const handlePlay = async () => {
    if (!audioUri) return;
    haptic.medium();
    await player.seekTo(0);
    player.play();
  };

  const handleHome = () => {
    navigation.replace('Main');
  };

  const handleNext = () => {
    haptic.medium();
    dispatch({ type: 'NEXT_TURN' });
  };

  const playEnabled = audioUri !== null;

  return (
    <PageLayout
      header={<RoleHeader role="hearing" />}
      footer={
        <View style={styles.footer}>
          <PrimaryButton
            label="처음으로"
            variant="secondary"
            size="lg"
            onPress={handleHome}
          />
          <PrimaryButton label="음성 입력하기" variant="hearing" size="lg" onPress={handleNext} />
        </View>
      }
    >
      <ScrollView contentContainerStyle={styles.body}>
        <Text style={styles.label}>상대가 보낸 내용</Text>
        <Text style={styles.korean}>{lastSignToSpeech?.korean ?? ''}</Text>
        <Pressable
          onPress={handlePlay}
          disabled={!playEnabled}
          accessibilityRole="button"
          accessibilityLabel="음성 다시 듣기"
          accessibilityState={{ disabled: !playEnabled }}
          style={({ pressed }) => [
            styles.playRow,
            !playEnabled && styles.playRowDisabled,
            pressed && playEnabled && styles.playRowPressed,
          ]}
        >
          <View style={[styles.playIcon, !playEnabled && styles.playIconDisabled]}>
            <Text style={[styles.playGlyph, !playEnabled && styles.playGlyphDisabled]}>▶</Text>
          </View>
          <Text style={[styles.playLabel, !playEnabled && styles.playLabelDisabled]}>
            음성 다시 듣기
          </Text>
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
    fontSize: fontSize.base,
    color: colors.text.secondary,
  },
  korean: {
    fontFamily: fontFamily.pretendardBold,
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
    paddingHorizontal: spacing[5],
    borderRadius: radius.full,
    backgroundColor: colors.hearing.bg,
    borderWidth: 1,
    borderColor: colors.hearing.border,
  },
  playRowPressed: {
    backgroundColor: colors.hearing.border,
    transform: [{ scale: 0.98 }],
  },
  playRowDisabled: {
    backgroundColor: colors.surface.card,
    borderColor: colors.border.default,
  },
  playIcon: {
    width: 36,
    height: 36,
    borderRadius: radius.full,
    backgroundColor: colors.hearing.action,
    alignItems: 'center',
    justifyContent: 'center',
  },
  playIconDisabled: {
    backgroundColor: colors.border.default,
  },
  playGlyph: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.base,
    color: colors.text.primary,
    marginLeft: 2,
  },
  playGlyphDisabled: {
    color: colors.text.muted,
  },
  playLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
  },
  playLabelDisabled: {
    color: colors.text.muted,
  },
  footer: {
    gap: spacing[3],
  },
});
