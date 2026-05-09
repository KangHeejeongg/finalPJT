import { Pressable, StyleSheet, Text } from 'react-native';

import { colors, fontFamily, fontSize, fontWeight, radius, spacing } from '@/lib/theme';

type Variant = 'hearing' | 'signer' | 'secondary';
type Size = 'xl' | 'lg' | 'md';

type Props = {
  label: string;
  onPress: () => void;
  variant?: Variant;
  size?: Size;
  disabled?: boolean;
};

const heightBy: Record<Size, number> = { xl: 76, lg: 56, md: 48 };
const labelSizeBy: Record<Size, number> = {
  xl: fontSize['2xl'],
  lg: fontSize['2xl'],
  md: fontSize.base,
};

const palette = {
  hearing: {
    bg: colors.hearing.action,
    bgPressed: colors.hearing.actionHover,
    fg: colors.hearing.actionFg,
    border: colors.hearing.action,
  },
  signer: {
    bg: colors.signer.action,
    bgPressed: colors.signer.actionHover,
    fg: colors.signer.actionFg,
    border: colors.signer.action,
  },
  secondary: {
    bg: 'transparent',
    bgPressed: colors.border.light,
    fg: colors.text.primary,
    border: colors.border.default,
  },
};

export const PrimaryButton = ({
  label,
  onPress,
  variant = 'hearing',
  size = 'lg',
  disabled,
}: Props) => {
  const tone = palette[variant];

  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [
        styles.root,
        {
          height: heightBy[size],
          backgroundColor: pressed ? tone.bgPressed : tone.bg,
          borderColor: tone.border,
          opacity: disabled ? 0.5 : 1,
          transform: [{ scale: pressed ? 0.98 : 1 }],
        },
      ]}
    >
      <Text style={[styles.label, { color: tone.fg, fontSize: labelSizeBy[size] }]}>
        {label}
      </Text>
    </Pressable>
  );
};

const styles = StyleSheet.create({
  root: {
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: spacing[5],
  },
  label: {
    fontFamily: fontFamily.pretendardSemibold,
    fontWeight: fontWeight.semibold,
  },
});
