import { Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, fontFamily, fontSize, fontWeight, radius, spacing } from '@/lib/theme';

type Role = 'hearing' | 'signer';

type Props = {
  role: Role;
  onClose?: () => void;
};

const labelByRole: Record<Role, string> = {
  hearing: '청인',
  signer: '농인',
};

const bgByRole: Record<Role, string> = {
  hearing: colors.hearing.bg,
  signer: colors.signer.bg,
};

export const RoleHeader = ({ role, onClose }: Props) => (
  <View style={styles.root}>
    <View style={[styles.badge, { backgroundColor: bgByRole[role] }]}>
      <Text style={styles.badgeLabel}>{labelByRole[role]}</Text>
    </View>
    {onClose && (
      <Pressable
        onPress={onClose}
        hitSlop={12}
        accessibilityRole="button"
        accessibilityLabel="닫기"
        style={({ pressed }) => [styles.closeBtn, pressed && styles.closeBtnPressed]}
      >
        <Text style={styles.closeIcon}>✕</Text>
      </Pressable>
    )}
  </View>
);

const styles = StyleSheet.create({
  root: {
    height: 56,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  badge: {
    paddingHorizontal: spacing[3],
    paddingVertical: spacing[1],
    borderRadius: radius.full,
  },
  badgeLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontWeight: fontWeight.semibold,
    fontSize: fontSize.sm,
    color: colors.text.primary,
  },
  closeBtn: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radius.full,
  },
  closeBtnPressed: {
    backgroundColor: colors.border.light,
  },
  closeIcon: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.xl,
    color: colors.text.primary,
  },
});
