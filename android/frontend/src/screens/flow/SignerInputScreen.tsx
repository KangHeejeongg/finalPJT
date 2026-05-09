import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { CameraGuideOverlay } from '@/components/CameraGuideOverlay';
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
import { RootStackParamList } from '@/navigation/RootStack';

// 농인 holder 화면. 안내 카피는 글로스 톤. 평문 원본 ↔ 글로스 매핑:
//   "수어로 대화를 시작해보세요"     → "수어\n대화 시작"
//   "버튼을 누르고 천천히 표현해주세요" → "버튼 누름 / 천천히 수어"
//   "수어 시작하기"                   → "수어 시작"
//   "잘 인식되고 있어요"               → "인식 / 좋다"
//   "수어 인식을 준비하고 있어요"     → "준비"
//
// chunk 4 범위: Idle 모드 (jetson SignerIdleScreen 미러 — 손 아이콘 + 안내 + 시작 버튼).
// chunk 5 범위: Recording 모드 (어두운 카메라 placeholder + REC + 검출 상태 mock + 취소·완료 액션 1:2).
// chunk 6: CameraGuideOverlay (가이드 SVG)
// chunk 7: useSignerDetectionState 훅 분리 (현재는 inline mock 타이머)
// signer_idle / signer_recording 두 state 모두 이 화면에 라우팅됨 (FlowSwitch).
type Navigation = NativeStackNavigationProp<RootStackParamList, 'Flow'>;

const STABLE_MS = 1500; // 검출 안정 mock 시간 — Stage 5-2에서 실 detection으로 교체

const formatTime = (total: number): string => {
  const m = String(Math.floor(total / 60)).padStart(2, '0');
  const s = String(total % 60).padStart(2, '0');
  return `${m}:${s}`;
};

export const SignerInputScreen = () => {
  const navigation = useNavigation<Navigation>();
  const { state, dispatch } = useFlow();
  const haptic = useHaptic();

  const isRecording = state === 'signer_recording';

  const handleStart = () => {
    haptic.medium();
    dispatch({ type: 'START_INPUT' });
  };

  const handleClose = () => {
    navigation.replace('Main');
  };

  if (isRecording) {
    return <SignerRecordingMode dispatch={dispatch} onClose={handleClose} />;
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

// Recording 모드 — 어두운 카메라 placeholder + 자동 REC mock + 좌·우 액션.
type RecordingProps = {
  dispatch: ReturnType<typeof useFlow>['dispatch'];
  onClose: () => void;
};

const SignerRecordingMode = ({ dispatch, onClose }: RecordingProps) => {
  const haptic = useHaptic();
  const [detection, setDetection] = useState<'preparing' | 'good'>('preparing');
  const [isExtracting, setIsExtracting] = useState(false);
  const [recSeconds, setRecSeconds] = useState(0);
  const stableTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const tickTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // mount 직후 STABLE_MS 후 자동 REC 시작 mock (Stage 5-2에서 실 detection으로 교체)
  useEffect(() => {
    stableTimerRef.current = setTimeout(() => {
      setDetection('good');
      setIsExtracting(true);
    }, STABLE_MS);
    return () => {
      if (stableTimerRef.current) clearTimeout(stableTimerRef.current);
    };
  }, []);

  // REC 타이머 — isExtracting일 때만 카운트
  useEffect(() => {
    if (!isExtracting) {
      setRecSeconds(0);
      return;
    }
    tickTimerRef.current = setInterval(() => setRecSeconds((s) => s + 1), 1000);
    return () => {
      if (tickTimerRef.current) clearInterval(tickTimerRef.current);
    };
  }, [isExtracting]);

  const handleCancel = () => {
    dispatch({ type: 'CANCEL' });
  };

  const handleStop = () => {
    haptic.medium();
    dispatch({ type: 'STOP_INPUT' });
  };

  return (
    <PageLayout
      header={<RoleHeader role="signer" onClose={onClose} />}
      footer={
        <View style={styles.actionsRow}>
          <View style={styles.cancelSlot}>
            <PrimaryButton
              label="취소"
              variant="secondary"
              size="lg"
              onPress={handleCancel}
            />
          </View>
          <View style={styles.stopSlot}>
            <PrimaryButton
              label="수어 완료"
              variant="signer"
              size="lg"
              onPress={handleStop}
              disabled={!isExtracting}
            />
          </View>
        </View>
      }
    >
      <View style={styles.cameraStage}>
        <CameraGuideOverlay />

        <View style={styles.statusOverlay}>
          <View
            style={[
              styles.statusPill,
              detection === 'good' ? styles.statusPillGood : styles.statusPillPreparing,
            ]}
          >
            <Text
              style={[
                styles.statusLabel,
                detection === 'good'
                  ? styles.statusLabelGood
                  : styles.statusLabelPreparing,
              ]}
            >
              {detection === 'good' ? '인식 / 좋다' : '준비'}
            </Text>
          </View>
        </View>

        {!isExtracting && <View style={styles.dimOverlay} />}

        {isExtracting && (
          <View style={styles.recIndicator}>
            <View style={styles.recDot} />
            <Text style={styles.recLabel}>REC · {formatTime(recSeconds)}</Text>
          </View>
        )}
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

  // Recording 모드
  cameraStage: {
    flex: 1,
    backgroundColor: '#1a1a18',
    borderRadius: radius.lg,
    overflow: 'hidden',
  },
  dimOverlay: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: 'rgba(0,0,0,0.4)',
  },
  statusOverlay: {
    position: 'absolute',
    top: spacing[3],
    left: 0,
    right: 0,
    alignItems: 'center',
    zIndex: 1,
  },
  statusPill: {
    paddingHorizontal: spacing[4],
    paddingVertical: spacing[2],
    borderRadius: radius.full,
    borderWidth: 1,
    backgroundColor: 'rgba(0,0,0,0.55)',
  },
  statusPillPreparing: {
    borderColor: 'rgba(255,255,255,0.4)',
  },
  statusPillGood: {
    borderColor: colors.signer.border,
  },
  statusLabel: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.base,
  },
  statusLabelPreparing: {
    color: 'rgba(255,255,255,0.85)',
  },
  statusLabelGood: {
    color: colors.signer.border,
  },
  recIndicator: {
    position: 'absolute',
    top: spacing[3],
    right: spacing[3],
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing[2],
    paddingHorizontal: spacing[4],
    paddingVertical: spacing[2],
    borderRadius: radius.md,
    backgroundColor: 'rgba(0,0,0,0.7)',
    zIndex: 2,
  },
  recDot: {
    width: 10,
    height: 10,
    borderRadius: radius.full,
    backgroundColor: '#ef4444',
  },
  recLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.base,
    color: '#f1efe8',
  },

  // Footer 1:2 ratio
  actionsRow: {
    flexDirection: 'row',
    gap: spacing[3],
  },
  cancelSlot: {
    flex: 1,
  },
  stopSlot: {
    flex: 2,
  },
});
