import { StyleSheet, View } from 'react-native';

import { colors } from '@/lib/theme';

// chunk 9에서 평문/글로스/오디오 반복 재생 통합 예정.
export const HearingResultScreen = () => <View style={styles.root} />;

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.surface.page,
  },
});
