import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
  useAudioRecorderState,
} from 'expo-audio';
import { useCallback, useState } from 'react';

const RECORDING_OPTIONS = {
  ...RecordingPresets.HIGH_QUALITY,
  isMeteringEnabled: true,
};

const STATUS_POLL_MS = 100;

export type MicPermission = 'idle' | 'granted' | 'denied';

export const useMicRecording = () => {
  const recorder = useAudioRecorder(RECORDING_OPTIONS);
  const state = useAudioRecorderState(recorder, STATUS_POLL_MS);
  const [permission, setPermission] = useState<MicPermission>('idle');

  const start = useCallback(async (): Promise<boolean> => {
    const status = await requestRecordingPermissionsAsync();
    if (!status.granted) {
      setPermission('denied');
      return false;
    }
    setPermission('granted');
    await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
    await recorder.prepareToRecordAsync();
    recorder.record();
    return true;
  }, [recorder]);

  const stop = useCallback(async (): Promise<string | null> => {
    await recorder.stop();
    return recorder.uri;
  }, [recorder]);

  return {
    permission,
    isRecording: state.isRecording,
    durationMillis: state.durationMillis,
    metering: state.metering,
    start,
    stop,
  };
};
