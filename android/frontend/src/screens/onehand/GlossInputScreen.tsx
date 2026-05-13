// 한손 수어 모집 — 방금 찍은 수어가 어떤 단어인지 입력 + 등록 확인 모달 + POST /api/one-hand-signs.
// frames만 서버에 전송. mp4(videoUri)는 ThankYouScreen의 reset()에서 정리(C6에서 cleanup 강화).
import { useState } from 'react';
import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import {
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';

import { ConfirmDialog } from '@/components/ConfirmDialog';
import { ErrorModal } from '@/components/ErrorModal';
import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { RoleHeader } from '@/components/RoleHeader';
import { useHaptic } from '@/hooks/useHaptic';
import { useOneHandSign } from '@/hooks/useOneHandSign';
import { createOneHandSign } from '@/lib/api/oneHandSign';
import {
  colors,
  fontFamily,
  fontSize,
  lineHeight,
  radius,
  spacing,
} from '@/lib/theme';
import { OneHandSignStackParamList } from '@/navigation/OneHandSignStack';

type Navigation = NativeStackNavigationProp<OneHandSignStackParamList, 'GlossInput'>;

const MAX_GLOSS_LENGTH = 20;

export const GlossInputScreen = () => {
  const navigation = useNavigation<Navigation>();
  const haptic = useHaptic();
  const {
    frames,
    setGloss,
    status,
    setStatus,
    errorMessage,
    setErrorMessage,
  } = useOneHandSign();

  const [localGloss, setLocalGloss] = useState('');
  const [confirmVisible, setConfirmVisible] = useState(false);
  const [errorVisible, setErrorVisible] = useState(false);

  const trimmed = localGloss.trim();
  const isSubmitting = status === 'submitting';
  const canSubmit = trimmed.length > 0 && !isSubmitting;

  // C6에서 다이얼로그 감싸기 전까지 단순 popToTop.
  const handleClose = () => navigation.popToTop();

  const handleConfirmOpen = () => {
    if (!canSubmit) return;
    haptic.medium();
    Keyboard.dismiss();
    setConfirmVisible(true);
  };

  const submit = async () => {
    if (!frames || frames.length === 0) {
      setStatus('error');
      setErrorMessage('좌표 데이터가 비어있어요. 처음부터 다시 진행해 주세요.');
      setErrorVisible(true);
      return;
    }
    try {
      setStatus('submitting');
      setGloss(trimmed);
      await createOneHandSign({ gloss: trimmed, frames });
      setStatus('done');
      navigation.reset({ index: 0, routes: [{ name: 'ThankYou' }] });
    } catch (e) {
      setStatus('error');
      const message =
        e instanceof Error && e.message
          ? e.message
          : '보내는 중에 문제가 생겼어요. 잠시 후 다시 시도해 주세요.';
      setErrorMessage(message);
      setErrorVisible(true);
    }
  };

  const handleSubmitFromDialog = () => {
    setConfirmVisible(false);
    void submit();
  };

  const handleRetry = () => {
    setErrorVisible(false);
    void submit();
  };

  const handleCancelError = () => {
    setErrorVisible(false);
    setStatus('idle');
  };

  return (
    <PageLayout
      header={<RoleHeader role="signer" onClose={handleClose} />}
      footer={
        <PrimaryButton
          label={isSubmitting ? '보내는 중…' : '확인'}
          variant="signer"
          size="lg"
          onPress={handleConfirmOpen}
          disabled={!canSubmit}
        />
      }
    >
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          contentContainerStyle={styles.body}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <View style={styles.heading}>
            <Text style={styles.title}>{'이 한손 수어는\n어떤 단어인가요?'}</Text>
            <Text style={styles.subtitle}>
              방금 찍은 수어의 뜻을 한국어로 짧게 적어주세요.
            </Text>
          </View>

          <View style={styles.inputBlock}>
            <TextInput
              style={styles.input}
              value={localGloss}
              onChangeText={setLocalGloss}
              placeholder="예: 안녕"
              placeholderTextColor={colors.text.muted}
              maxLength={MAX_GLOSS_LENGTH}
              autoFocus
              autoCorrect={false}
              returnKeyType="done"
              onSubmitEditing={handleConfirmOpen}
              editable={!isSubmitting}
            />
            <Text style={styles.counter}>
              {localGloss.length} / {MAX_GLOSS_LENGTH}
            </Text>
          </View>

          <View style={styles.hintBox}>
            <Text style={styles.hintTitle}>적을 때</Text>
            <Text style={styles.hintItem}>· 한 단어로 짧게 적어주세요</Text>
            <Text style={styles.hintItem}>· 조사(은/는/이/가) 없이 적어주세요</Text>
            <Text style={styles.hintItem}>· 같은 뜻이면 가장 자주 쓰는 말로 적어주세요</Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>

      <ConfirmDialog
        visible={confirmVisible}
        tone="signer"
        title="이 단어로 보낼까요?"
        message={`"${trimmed}"\n\n보내면 좌표 데이터가 서버에 저장돼요. 영상은 폰에만 남고 보내지지 않아요.`}
        confirmLabel="보내기"
        cancelLabel="다시 입력"
        onConfirm={handleSubmitFromDialog}
        onCancel={() => setConfirmVisible(false)}
      />

      <ErrorModal
        visible={errorVisible}
        tone="signer"
        title="보내지 못했어요"
        description={errorMessage ?? '잠시 후 다시 시도해 주세요.'}
        retryLabel="다시 시도"
        cancelLabel="취소"
        onRetry={handleRetry}
        onCancel={handleCancelError}
      />
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: {
    flexGrow: 1,
    paddingTop: spacing[2],
    paddingBottom: spacing[6],
    gap: spacing[6],
  },
  heading: {
    gap: spacing[3],
  },
  title: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize['3xl'],
    lineHeight: lineHeight['3xl'],
    color: colors.text.primary,
  },
  subtitle: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.lg,
    lineHeight: lineHeight.lg,
    color: colors.text.secondary,
  },
  inputBlock: {
    gap: spacing[2],
  },
  input: {
    height: 64,
    paddingHorizontal: spacing[4],
    borderRadius: radius.lg,
    borderWidth: 1.5,
    borderColor: colors.border.default,
    backgroundColor: colors.surface.screen,
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize['2xl'],
    color: colors.text.primary,
  },
  counter: {
    alignSelf: 'flex-end',
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.sm,
    color: colors.text.muted,
  },
  hintBox: {
    padding: spacing[5],
    borderRadius: radius.xl,
    backgroundColor: colors.signer.bg,
    gap: spacing[2],
  },
  hintTitle: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.base,
    color: colors.text.primary,
    marginBottom: spacing[1],
  },
  hintItem: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.base,
    lineHeight: lineHeight.base,
    color: colors.text.primary,
  },
});
