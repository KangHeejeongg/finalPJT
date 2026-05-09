import { StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { RoleHeader } from '@/components/RoleHeader';
import { useFlow } from '@/hooks/useFlow';
import { useHaptic } from '@/hooks/useHaptic';
import {
  colors,
  fontFamily,
  fontSize,
  lineHeight,
  radius,
  spacing,
} from '@/lib/theme';

// 농인 holder 화면. 안내 카피는 글로스 톤. 평문 원본 ↔ 글로스 매핑:
//   "수어로 대화를 시작해보세요"     → "수어\n대화 시작"
//   "버튼을 누르고 천천히 표현해주세요" → "버튼 누름 / 천천히 수어"
//   "수어 시작하기"                   → "수어 시작"
//
// chunk 4 범위: Idle 모드 (jetson SignerIdleScreen 미러 — 손 아이콘 + 안내 + 시작 버튼).
// chunk 5 범위: Recording 모드 (카메라 + REC + 검출 상태 + 취소·완료 액션).
//
// signer_idle / signer_recording 두 state 모두 이 화면에 라우팅됨 (FlowSwitch).
// 본 chunk에선 Idle 분기만 채우고 Recording은 placeholder 렌더 유지.
export const SignerInputScreen = () => {
  const { state, dispatch } = useFlow();
  const haptic = useHaptic();

  const isRecording = state === 'signer_recording';

  const handleStart = () => {
    haptic.medium();
    dispatch({ type: 'START_INPUT' });
  };

  if (isRecording) {
    // chunk 5에서 채움
    return (
      <PageLayout header={<RoleHeader role="signer" />}>
        <View style={styles.placeholderRecording} />
      </PageLayout>
    );
  }

  return (
    <PageLayout
      header={<RoleHeader role="signer" />}
      footer={
        <PrimaryButton
          label="수어 시작"
          variant="signer"
          size="lg"
          onPress={handleStart}
        />
      }
    >
      <View style={styles.body}>
        <View style={styles.handCircle}>
          <Text style={styles.handIcon}>✋</Text>
        </View>
        <View style={styles.textGroup}>
          <Text style={styles.hero}>{'수어\n대화 시작'}</Text>
          <Text style={styles.sub}>
            {'버튼 누름 '}
            <Text style={styles.subSlash}>/</Text>
            {' 천천히 수어'}
          </Text>
        </View>
      </View>
    </PageLayout>
  );
};

const HAND_CIRCLE_SIZE = 120;

const styles = StyleSheet.create({
  body: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing[8],
  },
  handCircle: {
    width: HAND_CIRCLE_SIZE,
    height: HAND_CIRCLE_SIZE,
    borderRadius: radius.full,
    backgroundColor: colors.signer.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  handIcon: {
    fontSize: 64,
  },
  textGroup: {
    alignItems: 'center',
    gap: spacing[3],
  },
  hero: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize['4xl'],
    lineHeight: lineHeight['4xl'],
    color: colors.text.primary,
    textAlign: 'center',
  },
  sub: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.xl,
    lineHeight: lineHeight.xl,
    color: colors.text.secondary,
    textAlign: 'center',
  },
  subSlash: {
    color: colors.signer.focusRing,
  },
  placeholderRecording: {
    flex: 1,
    backgroundColor: colors.surface.page,
  },
});
