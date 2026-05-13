// 한손 수어 모집 — 방금 녹화한 mp4 다시 재생.
// videoUri는 OneHandSignContext에 보관된 상태(프론트만 보관, 서버 전송 X).
// 진입 시 자동 1회 재생, [다시 재생]은 처음으로 seek + play.
import { useNavigation } from '@react-navigation/native';
import { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useVideoPlayer, VideoView } from 'expo-video';
import { StyleSheet, Text, View } from 'react-native';

import { PageLayout } from '@/components/PageLayout';
import { PrimaryButton } from '@/components/PrimaryButton';
import { RoleHeader } from '@/components/RoleHeader';
import { useHaptic } from '@/hooks/useHaptic';
import { useOneHandSign } from '@/hooks/useOneHandSign';
import {
  colors,
  fontFamily,
  fontSize,
  lineHeight,
  radius,
  spacing,
} from '@/lib/theme';
import { OneHandSignStackParamList } from '@/navigation/OneHandSignStack';

type Navigation = NativeStackNavigationProp<OneHandSignStackParamList, 'Playback'>;

export const PlaybackScreen = () => {
  const navigation = useNavigation<Navigation>();
  const haptic = useHaptic();
  const { videoUri } = useOneHandSign();

  // useVideoPlayer는 source 변경 시 재초기화. 모집 흐름에서는 한 번만 진입하므로 안정.
  const player = useVideoPlayer(videoUri, (p) => {
    p.loop = false;
    p.play();
  });

  const handleReplay = () => {
    haptic.medium();
    player.currentTime = 0;
    player.play();
  };

  const handleNext = () => {
    haptic.medium();
    navigation.navigate('GlossInput');
  };

  // C6에서 ConfirmDialog 감싸기 전까지 단순 popToTop.
  const handleClose = () => {
    navigation.popToTop();
  };

  return (
    <PageLayout
      header={<RoleHeader role="signer" onClose={handleClose} />}
      footer={
        <View style={styles.actionsRow}>
          <View style={styles.replaySlot}>
            <PrimaryButton
              label="다시 재생"
              variant="secondary"
              size="lg"
              onPress={handleReplay}
            />
          </View>
          <View style={styles.nextSlot}>
            <PrimaryButton
              label="다음"
              variant="signer"
              size="lg"
              onPress={handleNext}
              disabled={videoUri === null}
            />
          </View>
        </View>
      }
    >
      <View style={styles.body}>
        <View style={styles.videoStage}>
          {videoUri ? (
            <VideoView
              style={[StyleSheet.absoluteFillObject, styles.videoMirrored]}
              player={player}
              contentFit="contain"
              nativeControls={false}
              allowsFullscreen={false}
              allowsPictureInPicture={false}
            />
          ) : (
            <View style={[StyleSheet.absoluteFillObject, styles.emptyBox]}>
              <Text style={styles.emptyText}>녹화된 영상이 없어요</Text>
            </View>
          )}
        </View>

        <View style={styles.caption}>
          <Text style={styles.captionTitle}>방금 찍은 한손 수어예요</Text>
          <Text style={styles.captionSub}>
            잘 찍혔는지 다시 보고, 괜찮으면 다음으로 가서 어떤 단어인지 알려주세요.
          </Text>
        </View>
      </View>
    </PageLayout>
  );
};

const styles = StyleSheet.create({
  body: {
    flex: 1,
    gap: spacing[4],
  },
  // 카메라 stage와 같은 어두운 톤 유지.
  videoStage: {
    flex: 1,
    backgroundColor: '#1a1a18',
    borderRadius: radius.lg,
    overflow: 'hidden',
  },
  // front 카메라 녹화 원본은 좌우 반전되지 않은 상태라, 셀카처럼 보이도록 표시 단계에서 미러링.
  videoMirrored: {
    transform: [{ scaleX: -1 }],
  },
  emptyBox: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  emptyText: {
    fontFamily: fontFamily.pretendardMedium,
    fontSize: fontSize.lg,
    color: '#f1efe8',
  },
  caption: {
    gap: spacing[2],
    paddingHorizontal: spacing[1],
  },
  captionTitle: {
    fontFamily: fontFamily.pretendardBold,
    fontSize: fontSize.xl,
    lineHeight: lineHeight.xl,
    color: colors.text.primary,
  },
  captionSub: {
    fontFamily: fontFamily.pretendard,
    fontSize: fontSize.base,
    lineHeight: lineHeight.base,
    color: colors.text.secondary,
  },

  // Footer 1:2 ratio (다시 재생 1, 다음 2 — 다음이 메인 액션)
  actionsRow: {
    flexDirection: 'row',
    gap: spacing[3],
  },
  replaySlot: {
    flex: 1,
  },
  nextSlot: {
    flex: 2,
  },
});
