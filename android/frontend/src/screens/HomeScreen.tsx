import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useState } from 'react';
import { Button, StyleSheet, Text, View } from 'react-native';

import { speechToSignText } from '@/lib/api/translation';
import { theme } from '@/lib/theme';
import type { RootStackParamList } from '@/navigation/RootStack';

type Props = NativeStackScreenProps<RootStackParamList, 'Home'>;

export function HomeScreen({ navigation }: Props) {
  const [result, setResult] = useState<string>('아직 호출 안 함');
  const [loading, setLoading] = useState(false);

  async function handleTestApi() {
    setLoading(true);
    setResult('호출 중...');
    try {
      const data = await speechToSignText({ text: '안녕' });
      setResult(
        `OK — glosses: [${data.glosses.join(', ')}], frames: ${data.keypoint_payload.frames.length}`,
      );
    } catch (err) {
      setResult(`에러 — ${(err as Error).message}`);
    } finally {
      setLoading(false);
    }
  }

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Home</Text>
      <Button
        title={loading ? '호출 중...' : 'API 호출 테스트 (text→sign)'}
        onPress={handleTestApi}
        disabled={loading}
      />
      <Text style={styles.result} numberOfLines={4}>
        {result}
      </Text>
      <Button title="Detail로 이동" onPress={() => navigation.navigate('Detail')} />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: theme.spacing[3],
    backgroundColor: theme.colors.surface.page,
    padding: theme.spacing[4],
  },
  title: {
    fontFamily: theme.fontFamily.pretendard,
    fontSize: theme.fontSize['2xl'],
    fontWeight: theme.fontWeight.semibold,
    color: theme.colors.text.primary,
  },
  result: {
    fontFamily: theme.fontFamily.pretendard,
    fontSize: theme.fontSize.sm,
    color: theme.colors.text.secondary,
    textAlign: 'center',
  },
});
