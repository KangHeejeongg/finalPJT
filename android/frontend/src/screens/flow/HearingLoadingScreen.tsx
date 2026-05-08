import { StyleSheet, View } from 'react-native';

import { colors } from '@/lib/theme';

// chunk 8에서 Spinner + 안내 텍스트 + mock 응답 페치 통합 예정.
export const HearingLoadingScreen = () => <View style={styles.root} />;

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.surface.page,
  },
});
