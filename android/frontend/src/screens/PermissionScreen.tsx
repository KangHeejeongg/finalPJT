import AsyncStorage from '@react-native-async-storage/async-storage';
import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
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
import { PERMISSIONS_SEEN_KEY } from '@/navigation/permissionsFlag';
import { RootStackParamList } from '@/navigation/RootStack';

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Permission'>;

const permissions = [
  { label: '마이크', detail: '청인 모드에서 음성을 입력할 때 사용해요' },
  { label: '카메라', detail: '농인 모드에서 수어를 인식할 때 사용해요' },
] as const;

export const PermissionScreen = () => {
  const navigation = useNavigation<Navigation>();
  const haptic = useHaptic();

  const handleAllow = async () => {
    haptic.medium();
    await AsyncStorage.setItem(PERMISSIONS_SEEN_KEY, 'true');
    navigation.replace('Main');
  };

  return (
    <PageLayout
      footer={
        <PrimaryButton label="권한 허용하기" variant="hearing" size="lg" onPress={handleAllow} />
      }
    >
      <View style={styles.body}>
        <View style={styles.heroArea}>
          <Text style={styles.hero}>{'마이크와 카메라\n권한이 필요해요'}</Text>
          <Text style={styles.sub}>
            {'청인 모드에선 마이크,\n농인 모드에선 카메라를 사용해요.'}
          </Text>
        </View>

        <View style={styles.list}>
          {permissions.map((p) => (
            <View key={p.label} style={styles.row}>
              <View style={styles.rowText}>
                <Text style={styles.rowLabel}>{p.label}</Text>
                <Text style={styles.rowDetail}>{p.detail}</Text>
              </View>
              <Text style={styles.rowStatus} accessibilityLabel="권한 미허용">
                ✕
              </Text>
            </View>
          ))}
        </View>
      </View>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  body: {
    flex: 1,
    gap: spacing[8],
  },
  heroArea: {
    paddingTop: spacing[6],
    gap: spacing[4],
  },
  hero: {
    fontFamily: fontFamily.pretendardBold,
    fontWeight: fontWeight.bold,
    fontSize: fontSize['4xl'],
    lineHeight: lineHeight['4xl'],
    color: colors.text.primary,
  },
  sub: {
    fontFamily: fontFamily.pretendardMedium,
    fontWeight: fontWeight.medium,
    fontSize: fontSize.xl,
    lineHeight: lineHeight.xl,
    color: colors.text.secondary,
  },
  list: {
    gap: spacing[3],
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing[4],
    borderWidth: 1,
    borderColor: colors.border.default,
    borderRadius: radius.lg,
    paddingVertical: spacing[4],
    paddingHorizontal: spacing[5],
    backgroundColor: colors.surface.card,
  },
  rowText: {
    flex: 1,
    gap: spacing[1],
  },
  rowLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontWeight: fontWeight.semibold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
  },
  rowDetail: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.sm,
    lineHeight: lineHeight.sm,
    color: colors.text.secondary,
  },
  rowStatus: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.xl,
    color: colors.text.muted,
  },
});
