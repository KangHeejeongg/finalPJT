import { useEffect } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { GlossPill } from '@/components/GlossPill';
import { PageLayout } from '@/components/PageLayout';
import { RoleHeader } from '@/components/RoleHeader';
import { fetchMockSpeechToSign } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import {
  colors,
  fontFamily,
  fontSize,
  radius,
  spacing,
} from '@/lib/theme';


// 농인 holder 화면이라 안내 카피·라벨은 글로스 톤. 평문 원본 ↔ 글로스 매핑:
//   "상대가 보낸 내용" → "상대 / 말함"
//   "수어로 표현 중"   → "수어 / 표현"
// 평문(korean)은 농인 가독성 톤과 안 맞아 노출하지 않는다 (jetson SignerResultScreen 미러).
// 글로스 문장 → 아바타 영역 순서로 본문 구성. 아바타가 화면 대부분을 차지하도록 flex 1.
//
// chunk 2 범위: 본문 골격 (글로스 + Avatar placeholder).
// chunk 3 범위: footer 액션 (다시 보기 + 처음으로 + 내 차례).
export const SignerResultScreen = () => {
  const { lastSpeechToSign, setLastSpeechToSign } = useFlow();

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

  return (
    <PageLayout header={<RoleHeader role="signer" />}>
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

        <View style={styles.avatarStage}>
          <Text style={styles.avatarGlyph}>🧍</Text>
        </View>
      </View>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  body: {
    flex: 1,
    gap: spacing[5],
    paddingTop: spacing[3],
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
  // jetson AvatarVideoPlayer placeholder 미러 — 흰 카드 + 점선 peach 테두리.
  // 실 keypoint 렌더는 Stage 5-4에서 renderFrame 콜백으로 결합.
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
});
