import { StyleSheet, Text, View } from 'react-native';

import { colors, fontFamily, fontSize, fontWeight, radius, spacing } from '@/lib/theme';

type Tone = 'hearing' | 'signer';

type Props = {
  label: string;
  tone?: Tone;
};

const palette = {
  hearing: {
    bg: colors.hearing.bg,
    border: colors.hearing.border,
  },
  signer: {
    bg: colors.signer.bg,
    border: colors.signer.border,
  },
};

export const GlossPill = ({ label, tone = 'signer' }: Props) => {
  const tones = palette[tone];

  return (
    <View
      style={[
        styles.pill,
        { backgroundColor: tones.bg, borderColor: tones.border },
      ]}
    >
      <Text style={styles.label}>{label}</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  pill: {
    alignSelf: 'flex-start',
    paddingHorizontal: spacing[4],
    paddingVertical: spacing[2],
    borderRadius: radius.full,
    borderWidth: 1,
  },
  label: {
    fontFamily: fontFamily.pretendardSemibold,
    fontWeight: fontWeight.semibold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
  },
});
