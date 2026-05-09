// __DEV__ 한정 점프 패널.
// 와이어프레임 spec §10-X · jetson SignerDemoPanel 미러.
// 우하단 floating 버튼 → RN Modal BottomSheet → 8개 머신 state JUMP_TO + 시나리오 인덱스 선택.
// 결과 화면(signer_result, hearing_result)으로 점프할 때는 선택된 시나리오 데이터를 lastSpeechToSign/lastSignToSpeech에 미리 채워 넣는다.
// chunk 8: ErrorModal 트리거 추가 — 인식 실패 모달 카피·톤 검수용.

import { useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { ErrorModal } from '@/components/ErrorModal';
import type { FlowState } from '@/contexts/flowMachine';
import { mockScenarios } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import { colors, fontFamily, fontSize, radius, spacing } from '@/lib/theme';

const FAB_SIZE = 44;

type Target = {
  state: FlowState;
  label: string;
};

const TARGETS: readonly Target[] = [
  { state: 'hearing_idle', label: '① 청인 음성 — 대기' },
  { state: 'hearing_speaking', label: '① 청인 음성 — 말하는 중' },
  { state: 'hearing_loading', label: '청인 발화 — 전달 중' },
  { state: 'signer_result', label: '② 농인 — 응답 보기' },
  { state: 'signer_idle', label: '③ 농인 수어 — 대기' },
  { state: 'signer_recording', label: '③ 농인 수어 — 녹화 중' },
  { state: 'signer_loading', label: '농인 발화 — 전달 중' },
  { state: 'hearing_result', label: '④ 청인 — 응답 받기' },
];

type ErrorPreset = 'signer' | 'hearing';

export const DevJumpPanel = () => {
  const insets = useSafeAreaInsets();
  const { state, dispatch, setLastSpeechToSign, setLastSignToSpeech } = useFlow();
  const [open, setOpen] = useState(false);
  const [scenarioIndex, setScenarioIndex] = useState(0);
  const [errorPreset, setErrorPreset] = useState<ErrorPreset | null>(null);

  const jumpTo = (target: FlowState) => {
    const scenario = mockScenarios[scenarioIndex];
    if (target === 'signer_result') {
      setLastSpeechToSign(scenario.hearingToSigner);
    } else if (target === 'hearing_result') {
      setLastSignToSpeech(scenario.signerToHearing);
    }
    dispatch({ type: 'JUMP_TO', target });
    setOpen(false);
  };

  const triggerError = (preset: ErrorPreset) => {
    setErrorPreset(preset);
    setOpen(false);
  };

  const dismissError = () => setErrorPreset(null);

  const handleErrorRetry = () => {
    if (errorPreset === 'signer') {
      dispatch({ type: 'JUMP_TO', target: 'signer_recording' });
    } else if (errorPreset === 'hearing') {
      dispatch({ type: 'JUMP_TO', target: 'hearing_speaking' });
    }
    dismissError();
  };

  const handleErrorCancel = () => {
    if (errorPreset === 'signer') {
      dispatch({ type: 'JUMP_TO', target: 'signer_idle' });
    } else if (errorPreset === 'hearing') {
      dispatch({ type: 'JUMP_TO', target: 'hearing_idle' });
    }
    dismissError();
  };

  const errorContent =
    errorPreset === 'signer'
      ? {
          tone: 'signer' as const,
          title: '수어 인식 못함',
          description: '화면 / 상체 보이게\n다시 시도',
        }
      : errorPreset === 'hearing'
        ? {
            tone: 'hearing' as const,
            title: '음성을 인식하지 못했어요',
            description: '주변 소음을 줄이고\n마이크 가까이에서 다시 말씀해주세요',
          }
        : null;

  return (
    <>
      <Pressable
        onPress={() => setOpen(true)}
        style={styles.fab}
        accessibilityRole="button"
        accessibilityLabel="DEV 점프 패널 열기"
      >
        <Text style={styles.fabLabel}>DEV</Text>
      </Pressable>

      <Modal
        visible={open}
        transparent
        animationType="slide"
        onRequestClose={() => setOpen(false)}
      >
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)} />
        <View style={[styles.sheet, { paddingBottom: insets.bottom + spacing[4] }]}>
          <View style={styles.handle} />
          <Text style={styles.title}>DEV 점프 패널</Text>
          <Text style={styles.currentState}>현재 상태: {state}</Text>

          <Text style={styles.sectionTitle}>시나리오</Text>
          <View style={styles.scenarioRow}>
            {mockScenarios.map((scenario, index) => {
              const selected = index === scenarioIndex;
              return (
                <Pressable
                  key={scenario.id}
                  onPress={() => setScenarioIndex(index)}
                  style={[styles.scenarioChip, selected && styles.scenarioChipSelected]}
                >
                  <Text
                    style={[
                      styles.scenarioChipLabel,
                      selected && styles.scenarioChipLabelSelected,
                    ]}
                  >
                    {scenario.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>

          <Text style={styles.sectionTitle}>점프할 화면</Text>
          <ScrollView style={styles.targetList}>
            {TARGETS.map((target) => {
              const isCurrent = target.state === state;
              return (
                <Pressable
                  key={target.state}
                  onPress={() => jumpTo(target.state)}
                  style={[styles.targetRow, isCurrent && styles.targetRowCurrent]}
                >
                  <Text style={styles.targetLabel}>{target.label}</Text>
                  {isCurrent ? <Text style={styles.targetCurrentMark}>현재</Text> : null}
                </Pressable>
              );
            })}
          </ScrollView>

          <Text style={styles.sectionTitle}>에러 모달 트리거</Text>
          <View style={styles.errorRow}>
            <Pressable
              onPress={() => triggerError('signer')}
              style={styles.errorChip}
            >
              <Text style={styles.errorChipLabel}>수어 인식 실패</Text>
            </Pressable>
            <Pressable
              onPress={() => triggerError('hearing')}
              style={styles.errorChip}
            >
              <Text style={styles.errorChipLabel}>음성 인식 실패</Text>
            </Pressable>
          </View>

          <Pressable onPress={() => setOpen(false)} style={styles.closeButton}>
            <Text style={styles.closeLabel}>닫기</Text>
          </Pressable>
        </View>
      </Modal>

      {errorContent && (
        <ErrorModal
          visible={errorPreset !== null}
          tone={errorContent.tone}
          title={errorContent.title}
          description={errorContent.description}
          retryLabel="다시 시도"
          cancelLabel="취소"
          onRetry={handleErrorRetry}
          onCancel={handleErrorCancel}
        />
      )}
    </>
  );
};

const styles = StyleSheet.create({
  fab: {
    position: 'absolute',
    right: spacing[2],
    top: '50%',
    marginTop: -FAB_SIZE / 2,
    width: FAB_SIZE,
    height: FAB_SIZE,
    borderRadius: radius.full,
    backgroundColor: 'rgba(61, 53, 51, 0.7)',
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#000',
    shadowOpacity: 0.18,
    shadowOffset: { width: 0, height: 2 },
    shadowRadius: 4,
    elevation: 4,
    zIndex: 1000,
  },
  fabLabel: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.xs,
    color: colors.text.onAccent,
    letterSpacing: 0.5,
  },
  backdrop: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.4)',
  },
  sheet: {
    backgroundColor: colors.surface.screen,
    borderTopLeftRadius: radius.xl,
    borderTopRightRadius: radius.xl,
    paddingHorizontal: spacing[5],
    paddingTop: spacing[3],
    maxHeight: '80%',
  },
  handle: {
    alignSelf: 'center',
    width: 40,
    height: 4,
    borderRadius: radius.full,
    backgroundColor: colors.border.default,
    marginBottom: spacing[3],
  },
  title: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
  },
  currentState: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.xs,
    color: colors.text.muted,
    marginTop: spacing[1],
    marginBottom: spacing[4],
  },
  sectionTitle: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.sm,
    color: colors.text.secondary,
    marginBottom: spacing[2],
  },
  scenarioRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing[2],
    marginBottom: spacing[4],
  },
  scenarioChip: {
    paddingVertical: spacing[2],
    paddingHorizontal: spacing[4],
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.border.default,
    backgroundColor: colors.surface.screen,
  },
  scenarioChipSelected: {
    backgroundColor: colors.text.primary,
    borderColor: colors.text.primary,
  },
  scenarioChipLabel: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.sm,
    color: colors.text.primary,
  },
  scenarioChipLabelSelected: {
    fontFamily: fontFamily.pretendardSemibold,
    color: colors.text.onAccent,
  },
  targetList: {
    maxHeight: 320,
  },
  errorRow: {
    flexDirection: 'row',
    gap: spacing[2],
    marginBottom: spacing[4],
  },
  errorChip: {
    flex: 1,
    paddingVertical: spacing[3],
    paddingHorizontal: spacing[3],
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.status.error.border,
    backgroundColor: colors.status.error.bg,
    alignItems: 'center',
  },
  errorChipLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.sm,
    color: colors.status.error.text,
  },
  targetRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing[3],
    paddingHorizontal: spacing[3],
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border.light,
    marginBottom: spacing[2],
  },
  targetRowCurrent: {
    backgroundColor: colors.border.light,
    borderColor: colors.border.default,
  },
  targetLabel: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.base,
    color: colors.text.primary,
  },
  targetCurrentMark: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.xs,
    color: colors.text.muted,
  },
  closeButton: {
    alignItems: 'center',
    paddingVertical: spacing[4],
    marginTop: spacing[3],
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border.default,
  },
  closeLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.base,
    color: colors.text.primary,
  },
});
