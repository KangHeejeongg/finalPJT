import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { GlossPill } from '@/components/GlossPill';
import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { RoleHeader } from '@/components/RoleHeader';
import { fetchMockSignToSpeech } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import { useHaptic } from '@/hooks/useHaptic';
import {
  colors,
  fontFamily,
  fontSize,
  fontWeight,
  lineHeight,
  spacing,
} from '@/lib/theme';
import { RootStackParamList } from '@/navigation/RootStack';

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Flow'>;

export const HearingResultScreen = () => {
  const navigation = useNavigation<Navigation>();
  const { dispatch, lastSignToSpeech, setLastSignToSpeech } = useFlow();
  const haptic = useHaptic();

  useEffect(() => {
    if (lastSignToSpeech) return;
    if (!__DEV__) return;
    let cancelled = false;
    fetchMockSignToSpeech(0).then((r) => {
      if (cancelled) return;
      setLastSignToSpeech(r);
    });
    return () => {
      cancelled = true;
    };
  }, [lastSignToSpeech, setLastSignToSpeech]);

  const handleReplay = () => {
    haptic.medium();
  };

  const handleHome = () => {
    navigation.replace('Main');
  };

  const handleNext = () => {
    haptic.medium();
    dispatch({ type: 'NEXT_TURN' });
  };

  return (
    <PageLayout
      header={<RoleHeader role="hearing" />}
      footer={
        <View style={styles.footer}>
          <View style={styles.secondaryRow}>
            <View style={styles.secondarySlot}>
              <PrimaryButton
                label="반복 재생"
                variant="secondary"
                size="md"
                onPress={handleReplay}
              />
            </View>
            <View style={styles.secondarySlot}>
              <PrimaryButton
                label="처음으로"
                variant="secondary"
                size="md"
                onPress={handleHome}
              />
            </View>
          </View>
          <PrimaryButton label="다음" variant="hearing" size="lg" onPress={handleNext} />
        </View>
      }
    >
      <ScrollView contentContainerStyle={styles.body}>
        <Text style={styles.label}>상대가 보낸 내용</Text>
        <Text style={styles.korean}>{lastSignToSpeech?.korean ?? ''}</Text>
        {(lastSignToSpeech?.glosses ?? []).length > 0 && (
          <View style={styles.glossList}>
            {(lastSignToSpeech?.glosses ?? []).map((gloss, i) => (
              <GlossPill key={`${gloss}-${i}`} label={gloss} tone="hearing" />
            ))}
          </View>
        )}
      </ScrollView>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  body: {
    flexGrow: 1,
    gap: spacing[5],
    paddingTop: spacing[3],
  },
  label: {
    fontFamily: fontFamily.pretendardMedium,
    fontWeight: fontWeight.medium,
    fontSize: fontSize.sm,
    color: colors.text.secondary,
  },
  korean: {
    fontFamily: fontFamily.pretendardBold,
    fontWeight: fontWeight.bold,
    fontSize: fontSize['3xl'],
    lineHeight: lineHeight['3xl'],
    color: colors.text.primary,
  },
  glossList: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing[2],
  },
  footer: {
    gap: spacing[3],
  },
  secondaryRow: {
    flexDirection: 'row',
    gap: spacing[3],
  },
  secondarySlot: {
    flex: 1,
  },
});
