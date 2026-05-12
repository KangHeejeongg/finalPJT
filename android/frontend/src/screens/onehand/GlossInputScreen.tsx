// C5에서 단어 입력 + 등록 확인 모달 + POST /api/one-hand-signs 구현. 현재는 stub.
import { StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { RoleHeader } from '@/components/RoleHeader';
import { colors, fontFamily, fontSize } from '@/lib/theme';

export const GlossInputScreen = () => (
  <PageLayout header={<RoleHeader role="signer" />}>
    <View style={styles.body}>
      <Text style={styles.title}>GlossInput (stub)</Text>
    </View>
  </PageLayout>
);

const styles = StyleSheet.create({
  body: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  title: { fontFamily: fontFamily.pretendardBold, fontSize: fontSize['2xl'], color: colors.text.primary },
});
