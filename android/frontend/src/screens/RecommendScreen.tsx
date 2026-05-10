// 추천 화면 — 농인이 카테고리 + 글로스 시퀀스 조합 → 청인에게 TTS 전달.
// chunk 1엔 placeholder만. 본격 UI는 chunk 2, mock API는 chunk 3.
import { DrawerActions, useNavigation } from '@react-navigation/native';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { HapticToggle } from '@/components/HapticToggle';
import { PageLayout } from '@/components/PageLayout';
import {
  colors,
  fontFamily,
  fontSize,
  lineHeight,
  spacing,
} from '@/lib/theme';

export const RecommendScreen = () => {
  const navigation = useNavigation();

  const handleOpenDrawer = () =>
    navigation.dispatch(DrawerActions.openDrawer());

  return (
    <PageLayout
      header={
        <View style={styles.headerRow}>
          <View style={styles.headerLeft}>
            <Pressable
              onPress={handleOpenDrawer}
              accessibilityRole="button"
              accessibilityLabel="메뉴 열기"
              hitSlop={8}
            >
              <Text style={styles.menuGlyph}>☰</Text>
            </Pressable>
            <Text style={styles.appName}>오손도손</Text>
          </View>
          <HapticToggle />
        </View>
      }
    >
      <View style={styles.body}>
        <Text style={styles.hero}>{'추천 / 화면'}</Text>
        <Text style={styles.placeholder}>{'준비 중'}</Text>
      </View>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingTop: spacing[2],
  },
  headerLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing[3],
  },
  menuGlyph: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize['2xl'],
    color: colors.text.primary,
  },
  appName: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.lg,
    color: colors.text.secondary,
  },
  body: {
    flex: 1,
    alignItems: 'flex-start',
    justifyContent: 'center',
    gap: spacing[4],
  },
  hero: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize['4xl'],
    lineHeight: lineHeight['4xl'],
    color: colors.text.primary,
  },
  placeholder: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.xl,
    lineHeight: lineHeight.xl,
    color: colors.text.muted,
  },
});
