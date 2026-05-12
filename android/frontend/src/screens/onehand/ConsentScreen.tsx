// 한손 수어 모집 — 안내 + 동의하고 시작.
// 헤더는 MainScreen 톤(햄버거 + 앱명), 액션은 signer 톤.
import { DrawerActions, useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { useHaptic } from '@/hooks/useHaptic';
import {
  colors,
  fontFamily,
  fontSize,
  lineHeight,
  radius,
  spacing,
} from '@/lib/theme';
import { OneHandSignStackParamList } from '@/navigation/OneHandSignStack';

type Navigation = NativeStackNavigationProp<OneHandSignStackParamList, 'Consent'>;

export const ConsentScreen = () => {
  const navigation = useNavigation<Navigation>();
  const haptic = useHaptic();

  const handleOpenDrawer = () => navigation.dispatch(DrawerActions.openDrawer());

  const handleStart = () => {
    haptic.medium();
    navigation.navigate('Record');
  };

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
        </View>
      }
      footer={
        <PrimaryButton
          label="동의하고 시작"
          variant="signer"
          size="lg"
          onPress={handleStart}
        />
      }
    >
      <ScrollView
        contentContainerStyle={styles.body}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.heroIconWrap}>
          <Text style={styles.heroIcon}>🤝</Text>
        </View>
        <Text style={styles.hero}>{'한손 수어를\n함께 모아요'}</Text>

        <View style={styles.paragraphs}>
          <Text style={styles.paragraph}>
            청인이 줄임말을 쓰듯, 농인도 일상에서 한손 수어로 짧게 표현해요. 지금 오손도손은 한손 수어 데이터가 부족해서 잘 알아듣지 못하는 단어가 많아요.
          </Text>
          <Text style={styles.paragraph}>
            보내주신 수어 데이터는 오손도손이 한손 수어도 알아들을 수 있게 학습하는 데 쓰여요.
          </Text>
        </View>

        <View style={styles.notice}>
          <Text style={styles.noticeTitle}>모으는 내용</Text>
          <Text style={styles.noticeItem}>· 손과 몸의 움직임 좌표(점)</Text>
          <Text style={styles.noticeItem}>· 입력하신 한손 수어 단어의 뜻</Text>
          <Text style={styles.noticeFootnote}>
            영상은 본인 확인용으로만 폰에 잠깐 머물고, 서버에는 좌표만 전달돼요.
          </Text>
        </View>
      </ScrollView>
    </PageLayout>
  );
};

const HERO_ICON_SIZE = 96;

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
    flexGrow: 1,
    paddingTop: spacing[2],
    paddingBottom: spacing[6],
    gap: spacing[6],
  },
  heroIconWrap: {
    width: HERO_ICON_SIZE,
    height: HERO_ICON_SIZE,
    borderRadius: radius.full,
    backgroundColor: colors.signer.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  heroIcon: {
    fontSize: 48,
  },
  hero: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize['4xl'],
    lineHeight: lineHeight['4xl'],
    color: colors.text.primary,
  },
  paragraphs: {
    gap: spacing[3],
  },
  paragraph: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.lg,
    lineHeight: lineHeight.lg,
    color: colors.text.secondary,
  },
  notice: {
    marginTop: spacing[2],
    padding: spacing[5],
    borderRadius: radius.xl,
    backgroundColor: colors.signer.bg,
    gap: spacing[2],
  },
  noticeTitle: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
    marginBottom: spacing[1],
  },
  noticeItem: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.base,
    lineHeight: lineHeight.base,
    color: colors.text.primary,
  },
  noticeFootnote: {
    marginTop: spacing[2],
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.sm,
    lineHeight: lineHeight.sm,
    color: colors.text.secondary,
  },
});
