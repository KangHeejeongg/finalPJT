import { StyleSheet, View } from 'react-native';

import { colors } from '@/lib/theme';

// Stage 4b에서 Spinner + 안내 텍스트 통합 예정.
export const SignerLoadingScreen = () => <View style={styles.root} />;

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.surface.page,
  },
});
