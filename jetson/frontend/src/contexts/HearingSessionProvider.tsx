import type { ReactNode } from 'react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { type HearingAction,type HearingDispatch,useHearingFlow } from '@/hooks/useHearingFlow';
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

const HEARING_AUTO_CLEAR_ACTIONS: ReadonlySet<HearingAction['type']> = new Set([
  'START_RECORDING',
  'CANCEL',
  'RESET',
  'ANSWER',
]);

// STT/speech_to_sign 파이프라인 실패 — 사용자에게 음성 인식 실패 모달로 노출
// (backend/app/websocket/handlers.py 의 send_error 메시지 기준)
const RECOGNITION_FAILURE_MESSAGES: ReadonlySet<string> = new Set([
  'speech_to_sign pipeline failed',
]);

// 송신 후 응답 대기 타임아웃 — 백엔드가 처리 중 멈추거나 메시지 유실 시 사용자 보호
const RESPONSE_TIMEOUT_MS = 30_000;

export const HearingSessionProvider = ({ children }: HearingSessionProviderProps) => {
  const { state, dispatch: rawDispatch } = useHearingFlow();
  const [lastResult, setLastResult] = useState<SignToSpeechResult | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [recognitionError, setRecognitionError] = useState<string | null>(null);
  const [timeoutError, setTimeoutError] = useState<string | null>(null);
  const timeoutIdRef = useRef<number | null>(null);

  const clearResponseTimeout = useCallback(() => {
    if (timeoutIdRef.current !== null) {
      window.clearTimeout(timeoutIdRef.current);
      timeoutIdRef.current = null;
    }
  }, []);

  const dispatch = useCallback<HearingDispatch>(
    (action) => {
      if (HEARING_AUTO_CLEAR_ACTIONS.has(action.type)) {
        setErrorMessage(null);
        clearResponseTimeout();
      }
      rawDispatch(action);
    },
    [rawDispatch, clearResponseTimeout],
  );

  const startResponseTimeout = useCallback(() => {
    clearResponseTimeout();
    timeoutIdRef.current = window.setTimeout(() => {
      timeoutIdRef.current = null;
      // dispatch CANCEL이 자동 clear에서 errorMessage/timer만 정리하고 timeoutError는 유지함
      dispatch({ type: 'CANCEL' });
      setTimeoutError('응답이 늦어지고 있어요.');
    }, RESPONSE_TIMEOUT_MS);
  }, [dispatch, clearResponseTimeout]);

  const handleMessage = useCallback(
    (msg: HearingIncomingMessage) => {
      switch (msg.type) {
        case 'sign_to_speech_result':
          clearResponseTimeout();
          setLastResult({
            source: msg.source,
            glosses: msg.glosses,
            korean: msg.korean,
            audio_url: msg.audio_url,
            audio: msg.audio,
          });
          dispatch({ type: 'RECEIVE_REPLY' });
          break;
        case 'peer_disconnected':
          // 응답 대기 중에 상대가 끊기면 결과가 못 옴 — RESET 후 에러 표시
          // dispatch(RESET)이 errorMessage를 자동 clear하므로 setErrorMessage는 그 뒤에 호출해 덮어씀
          if (state === 'loading' || state === 'delivered') {
            clearResponseTimeout();
            dispatch({ type: 'RESET' });
            setErrorMessage('상대방과의 연결이 끊겼습니다');
          }
          break;
        case 'peer_unavailable':
          clearResponseTimeout();
          setErrorMessage(msg.message);
          setLastResult(null);
          dispatch({ type: 'RESET' });
          break;
        case 'error':
          // 백엔드가 명시 에러를 보냈다면 응답이 도달한 것 — 타이머는 즉시 정리
          clearResponseTimeout();
          if (RECOGNITION_FAILURE_MESSAGES.has(msg.message)) {
            // STT/파이프라인 실패 → 모달로 띄우고 idle 복귀. 사용자가 모달 확인 시 재녹음 시작
            setRecognitionError(msg.message);
            dispatch({ type: 'CANCEL' });
          } else {
            setErrorMessage(msg.message);
          }
          break;
        case 'connected':
        case 'peer_connected':
        case 'processing':
        case 'pong':
        default:
          break;
      }
    },
    [dispatch, state, clearResponseTimeout],
  );

  const { readyState, peerConnected, send } = useWebSocket<
    HearingIncomingMessage,
    HearingOutgoingMessage
  >({
    path: '/ws/hearing',
    onMessage: handleMessage,
  });

  const clearError = useCallback(() => setErrorMessage(null), []);
  const clearRecognitionError = useCallback(() => setRecognitionError(null), []);
  const clearTimeoutError = useCallback(() => setTimeoutError(null), []);

  const sendText = useCallback(
    (text: string) => {
      send({ type: 'hearing_text', text });
      dispatch({ type: 'STOP_RECORDING' });
      // BE가 hearing 채널로 전달 확인 메시지를 보내지 않으므로 WS 송신 직후
      // 자체적으로 delivered로 전이. 이후 농인 답변(sign_to_speech_result)
      // 도달 시 RECEIVE_REPLY로 result 진입, 미도달 시 30초 타임아웃이 fail-safe.
      dispatch({ type: 'DELIVERED' });
      startResponseTimeout();
    },
    [send, dispatch, startResponseTimeout],
  );

  const sendAudio = useCallback(
    (audioBase64: string, format: AudioFormat) => {
      send({ type: 'hearing_audio', audio_base64: audioBase64, format });
      dispatch({ type: 'STOP_RECORDING' });
      // BE가 hearing 채널로 전달 확인 메시지를 보내지 않으므로 WS 송신 직후
      // 자체적으로 delivered로 전이. 이후 농인 답변(sign_to_speech_result)
      // 도달 시 RECEIVE_REPLY로 result 진입, 미도달 시 30초 타임아웃이 fail-safe.
      dispatch({ type: 'DELIVERED' });
      startResponseTimeout();
    },
    [send, dispatch, startResponseTimeout],
  );

  // 언마운트 시 타이머 정리
  useEffect(() => {
    return () => {
      if (timeoutIdRef.current !== null) {
        window.clearTimeout(timeoutIdRef.current);
        timeoutIdRef.current = null;
      }
    };
  }, []);

  const value = useMemo<HearingSessionValue>(
    () => ({
      state,
      dispatch,
      readyState,
      peerConnected,
      lastResult,
      errorMessage,
      recognitionError,
      timeoutError,
      clearError,
      clearRecognitionError,
      clearTimeoutError,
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
      recognitionError,
      timeoutError,
      clearError,
      clearRecognitionError,
      clearTimeoutError,
      sendText,
      sendAudio,
    ],
  );

  return <HearingSessionContext.Provider value={value}>{children}</HearingSessionContext.Provider>;
};
