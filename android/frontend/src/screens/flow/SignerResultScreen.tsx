import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { GlossPill } from '@/components/GlossPill';
import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { RoleHeader } from '@/components/RoleHeader';
import { fetchMockSpeechToSign } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import { useHaptic } from '@/hooks/useHaptic';
import {
  colors,
  fontFamily,
  fontSize,
  radius,
  spacing,
} from '@/lib/theme';
import { RootStackParamList } from '@/navigation/RootStack';

// 농인 holder 화면이라 안내 카피·라벨은 글로스 톤. 평문 원본 ↔ 글로스 매핑:
//   "상대가 보낸 내용" → "상대 / 말함"
//   "다시 보기"        → "다시 보기" (행동 명령형은 평문 OK)
//   "처음으로"          → "처음으로" (행동 명령형은 평문 OK)
//   "내 차례"           → "내 차례" (행동 명령형은 평문 OK)
// 평문(korean)은 농인 가독성 톤과 안 맞아 노출하지 않는다 (jetson SignerResultScreen 미러).
// 글로스 문장 → 다시 보기 인라인 → Avatar 순서. Avatar는 flex 1로 본문 대부분 차지.
// replayNonce는 Stage 5-4에서 AvatarVideoPlayer로 전달돼 처음부터 재생 트리거.
type Navigation = NativeStackNavigationProp<RootStackParamList, 'Flow'>;

export const SignerResultScreen = () => {
  const navigation = useNavigation<Navigation>();
  const { dispatch, lastSpeechToSign, setLastSpeechToSign } = useFlow();
  const haptic = useHaptic();
  const [replayNonce, setReplayNonce] = useState(0);

  useEffect(() => {
    if (lastSpeechToSign) return;
    if (!__DEV__) return;
    let cancelled = false;
    fetchMockSpeechToSign(0).then((r) => {
      if (cancelled) return;
      setLastSpeechToSign(r);
    });
    return () => {
      cancelled = true;
    };
  }, [lastSpeechToSign, setLastSpeechToSign]);

  const handleReplay = () => {
    haptic.medium();
    setReplayNonce((n) => n + 1);
    dispatch({ type: 'REPLAY' });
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
      header={<RoleHeader role="signer" />}
      footer={
        <View style={styles.footer}>
          <PrimaryButton
            label="처음으로"
            variant="secondary"
            size="lg"
            onPress={handleHome}
          />
          <PrimaryButton
            label="내 차례"
            variant="signer"
            size="lg"
            onPress={handleNext}
          />
        </View>
      }
    >
      <View style={styles.body}>
        <View style={styles.glossArea}>
          <Text style={styles.label}>{'상대 / 말함'}</Text>
          {(lastSpeechToSign?.glosses ?? []).length > 0 && (
            <View style={styles.glossList}>
              {(lastSpeechToSign?.glosses ?? []).map((gloss, i) => (
                <GlossPill key={`${gloss}-${i}`} label={gloss} tone="signer" />
              ))}
            </View>
          )}
        </View>

        <Pressable
          onPress={handleReplay}
          accessibilityRole="button"
          accessibilityLabel="수어 다시 보기"
          style={({ pressed }) => [styles.replayRow, pressed && styles.replayRowPressed]}
        >
          <View style={styles.replayIcon}>
            <Text style={styles.replayGlyph}>▶</Text>
          </View>
          <Text style={styles.replayLabel}>다시 보기</Text>
        </Pressable>

        <View key={`avatar-${replayNonce}`} style={styles.avatarStage}>
          <Text style={styles.avatarGlyph}>🧍</Text>
        </View>
      </View>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  body: {
    flex: 1,
    gap: spacing[6],
    paddingTop: spacing[4],
  },
  glossArea: {
    gap: spacing[3],
  },
  label: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.base,
    color: colors.text.secondary,
  },
  glossList: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing[2],
  },
  // 액션 톤 — signer.action 진한 peach 필드 + 흰 ▶ 아이콘 원형. badge·gloss와 시각적으로 구분.
  replayRow: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing[3],
    paddingVertical: spacing[3],
    paddingHorizontal: spacing[5],
    borderRadius: radius.full,
    backgroundColor: colors.signer.action,
  },
  replayRowPressed: {
    backgroundColor: colors.signer.actionHover,
    transform: [{ scale: 0.98 }],
  },
  replayIcon: {
    width: 36,
    height: 36,
    borderRadius: radius.full,
    backgroundColor: colors.surface.screen,
    alignItems: 'center',
    justifyContent: 'center',
  },
  replayGlyph: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.base,
    color: colors.signer.focusRing,
    marginLeft: 2,
  },
  replayLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
  },
  // jetson AvatarVideoPlayer placeholder 미러 — 흰 카드 + 점선 peach 테두리.
  // replayNonce는 현재 미사용 (Stage 5-4에서 AvatarVideoPlayer로 전달).
  avatarStage: {
    flex: 1,
    backgroundColor: colors.surface.screen,
    borderWidth: 2,
    borderColor: colors.signer.border,
    borderStyle: 'dashed',
    borderRadius: radius.xl,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarGlyph: {
    fontSize: 200,
    lineHeight: 220,
  },
  footer: {
    gap: spacing[3],
  },
});
