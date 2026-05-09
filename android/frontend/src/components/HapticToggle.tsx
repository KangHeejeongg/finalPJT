import { StyleSheet, Switch, Text, View } from 'react-native';

import { useHapticPreference } from '@/hooks/useHapticPreference';
import { colors, fontFamily, fontSize, fontWeight, spacing } from '@/lib/theme';

export const HapticToggle = () => {
  const { enabled, setEnabled } = useHapticPreference();

  return (
    <View style={styles.row}>
      <Text style={styles.label}>진동 알림</Text>
      <Switch
        value={enabled}
        onValueChange={setEnabled}
        trackColor={{ false: colors.border.default, true: colors.hearing.action }}
        thumbColor={colors.surface.screen}
        ios_backgroundColor={colors.border.default}
      />
    </View>
  );
};

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing[4],
    paddingVertical: spacing[3],
  },
  label: {
    fontFamily: fontFamily.pretendardMedium,
    fontWeight: fontWeight.medium,
    fontSize: fontSize.base,
    color: colors.text.secondary,
  },
});
