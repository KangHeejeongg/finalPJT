import { StyleSheet, View } from 'react-native';

import { colors } from '@/lib/theme';

// Stage 4b에서 카메라 프리뷰 + Idle/Recording 모드 통합 예정.
export const SignerInputScreen = () => <View style={styles.root} />;

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.surface.page,
  },
});
