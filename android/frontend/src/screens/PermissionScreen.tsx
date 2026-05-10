import AsyncStorage from '@react-native-async-storage/async-storage';
import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import {
  getRecordingPermissionsAsync,
  requestRecordingPermissionsAsync,
} from 'expo-audio';
import { useCameraPermissions } from 'expo-camera';
import { useEffect, useState } from 'react';
import { Linking, StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { useHaptic } from '@/hooks/useHaptic';
import {
  colors,
  fontFamily,
  fontSize,
  lineHeight,
  radius,
  spacing,
} from '@/lib/theme';
import { PERMISSIONS_SEEN_KEY } from '@/navigation/permissionsFlag';
import { RootStackParamList } from '@/navigation/RootStack';

type Navigation = NativeStackNavigationProp<RootStackParamList, 'Permission'>;

type PermissionItem = {
  key: 'mic' | 'camera';
  label: string;
  detail: string;
};

const permissions: readonly PermissionItem[] = [
  { key: 'mic', label: '마이크', detail: '청인 모드에서 음성을 입력할 때 사용해요' },
  { key: 'camera', label: '카메라', detail: '농인 모드에서 수어를 인식할 때 사용해요' },
];

export const PermissionScreen = () => {
  const navigation = useNavigation<Navigation>();
  const haptic = useHaptic();
  const [micGranted, setMicGranted] = useState(false);
  const [cameraPermission, requestCameraPermission] = useCameraPermissions();
  const [requestedOnce, setRequestedOnce] = useState(false);

  // 진입 시 마이크 권한 현재 상태 확인 (카메라는 useCameraPermissions가 자동 확인)
  useEffect(() => {
    let cancelled = false;
    void getRecordingPermissionsAsync().then((mic) => {
      if (cancelled) return;
      setMicGranted(mic.granted);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const cameraGranted = cameraPermission?.granted ?? false;

  // 둘 다 granted → 플래그 set 후 Main
  useEffect(() => {
    if (!micGranted || !cameraGranted) return;
    void AsyncStorage.setItem(PERMISSIONS_SEEN_KEY, 'true').then(() => {
      navigation.replace('Main');
    });
  }, [micGranted, cameraGranted, navigation]);

  const handleRequest = async () => {
    haptic.medium();
    const mic = await requestRecordingPermissionsAsync();
    setMicGranted(mic.granted);
    await requestCameraPermission();
    setRequestedOnce(true);
  };

  const handleOpenSettings = () => {
    void Linking.openSettings();
  };

  const partialDenied =
    requestedOnce && (!micGranted || !cameraGranted);

  return (
    <PageLayout
      footer={
        partialDenied ? (
          <PrimaryButton
            label="시스템 설정으로 이동"
            variant="secondary"
            size="lg"
            onPress={handleOpenSettings}
          />
        ) : (
          <PrimaryButton
            label="권한 허용하기"
            variant="hearing"
            size="lg"
            onPress={handleRequest}
          />
        )
      }
    >
      <View style={styles.body}>
        <View style={styles.heroArea}>
          <Text style={styles.hero}>{'마이크와 카메라\n권한이 필요해요'}</Text>
          <Text style={styles.sub}>
            {partialDenied
              ? '거부된 권한이 있어요.\n시스템 설정에서 허용 후 돌아와주세요.'
              : '청인 모드에선 마이크,\n농인 모드에선 카메라를 사용해요.'}
          </Text>
        </View>

        <View style={styles.list}>
          {permissions.map((p) => {
            const granted = p.key === 'mic' ? micGranted : cameraGranted;
            const denied = requestedOnce && !granted;
            const mark = granted ? '✓' : '✕';
            const markStyle = granted
              ? styles.rowStatusGranted
              : denied
                ? styles.rowStatusDenied
                : styles.rowStatusPending;
            return (
              <View key={p.key} style={styles.row}>
                <View style={styles.rowText}>
                  <Text style={styles.rowLabel}>{p.label}</Text>
                  <Text style={styles.rowDetail}>{p.detail}</Text>
                </View>
                <Text
                  style={[styles.rowStatus, markStyle]}
                  accessibilityLabel={
                    granted ? '권한 허용됨' : denied ? '권한 거부됨' : '권한 미허용'
                  }
                >
                  {mark}
                </Text>
              </View>
            );
          })}
        </View>
      </View>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  body: {
    flex: 1,
    gap: spacing[8],
  },
  heroArea: {
    paddingTop: spacing[6],
    gap: spacing[4],
  },
  hero: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize['4xl'],
    lineHeight: lineHeight['4xl'],
    color: colors.text.primary,
  },
  sub: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.xl,
    lineHeight: lineHeight.xl,
    color: colors.text.secondary,
  },
  list: {
    gap: spacing[3],
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing[4],
    borderWidth: 1,
    borderColor: colors.border.default,
    borderRadius: radius.lg,
    paddingVertical: spacing[4],
    paddingHorizontal: spacing[5],
    backgroundColor: colors.surface.card,
  },
  rowText: {
    flex: 1,
    gap: spacing[1],
  },
  rowLabel: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.lg,
    color: colors.text.primary,
  },
  rowDetail: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.sm,
    lineHeight: lineHeight.sm,
    color: colors.text.secondary,
  },
  rowStatus: {
    fontFamily: fontFamily.pretendardSemibold,
    fontSize: fontSize.xl,
  },
  rowStatusPending: {
    color: colors.text.muted,
  },
  rowStatusGranted: {
    color: colors.hearing.focusRing,
  },
  rowStatusDenied: {
    color: colors.status.error.text,
  },
});
