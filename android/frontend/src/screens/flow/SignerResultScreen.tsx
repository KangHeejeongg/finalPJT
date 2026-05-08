import { StyleSheet, View } from 'react-native';

import { colors } from '@/lib/theme';

// Stage 4b에서 아바타 + 평문 + 글로스 통합 예정.
export const SignerResultScreen = () => <View style={styles.root} />;

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.surface.page,
  },
});
