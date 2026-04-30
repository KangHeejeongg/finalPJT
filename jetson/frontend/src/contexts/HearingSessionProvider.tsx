import type { ReactNode } from 'react';
import { useCallback, useMemo, useState } from 'react';

import { useHearingFlow } from '@/hooks/useHearingFlow';
import { useWebSocket } from '@/hooks/useWebSocket';
import type {
  AudioFormat,
  HearingIncomingMessage,
  HearingOutgoingMessage,
  SignToSpeechResult,
} from '@/types/ws';

import type { HearingSessionValue } from './HearingSessionContext';
import { HearingSessionContext } from './HearingSessionContext';

type HearingSessionProviderProps = {
  children: ReactNode;
};

export const HearingSessionProvider = ({ children }: HearingSessionProviderProps) => {
  const { state, dispatch } = useHearingFlow();
  const [lastResult, setLastResult] = useState<SignToSpeechResult | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // WS 메시지 -> 상태 머신 액션 라우팅 (이벤트 콜백 — useEffect 본문이 아님)
  const handleMessage = useCallback(
    (msg: HearingIncomingMessage) => {
      switch (msg.type) {
        case 'sign_to_speech_result':
          setLastResult({
            source: msg.source,
            glosses: msg.glosses,
            korean: msg.korean,
            audio: msg.audio,
          });
          dispatch({ type: 'RECEIVE_REPLY' });
          break;
        case 'peer_unavailable':
          setErrorMessage(msg.message);
          setLastResult(null);
          dispatch({ type: 'RESET' });
          break;
        case 'error':
          // 상태 유지하고 에러만 노출. UI에서 toast/banner로 처리
          setErrorMessage(msg.message);
          break;
        case 'processing':
        case 'pong':
        default:
          break;
      }
    },
    [dispatch],
  );

  const { readyState, peerConnected, send } = useWebSocket<
    HearingIncomingMessage,
    HearingOutgoingMessage
  >({
    path: '/ws/hearing',
    onMessage: handleMessage,
  });

  const clearError = useCallback(() => setErrorMessage(null), []);

  const sendText = useCallback(
    (text: string) => {
      send({ type: 'hearing_text', text });
      dispatch({ type: 'STOP_RECORDING' });
    },
    [send, dispatch],
  );

  const sendAudio = useCallback(
    (audioBase64: string, format: AudioFormat) => {
      send({ type: 'hearing_audio', audio_base64: audioBase64, format });
      dispatch({ type: 'STOP_RECORDING' });
    },
    [send, dispatch],
  );

  const value = useMemo<HearingSessionValue>(
    () => ({
      state,
      dispatch,
      readyState,
      peerConnected,
      lastResult,
      errorMessage,
      clearError,
      sendText,
      sendAudio,
    }),
    [
      state,
      dispatch,
      readyState,
      peerConnected,
      lastResult,
      errorMessage,
      clearError,
      sendText,
      sendAudio,
    ],
  );

  return (
    <HearingSessionContext.Provider value={value}>{children}</HearingSessionContext.Provider>
  );
};
