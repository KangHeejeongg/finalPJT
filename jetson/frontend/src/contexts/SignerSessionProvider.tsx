import type { ReactNode } from 'react';
import { useCallback, useMemo, useState } from 'react';

import type { SignerAction, SignerDispatch } from '@/hooks/useSignerFlow';
import { useSignerFlow } from '@/hooks/useSignerFlow';
import { useWebSocket } from '@/hooks/useWebSocket';
import type {
  SignerFrame,
  SignerIncomingMessage,
  SignerOutgoingMessage,
  SpeechToSignResult,
} from '@/types/ws';

import type { SignerSessionValue } from './SignerSessionContext';
import { SignerSessionContext } from './SignerSessionContext';

type SignerSessionProviderProps = {
  children: ReactNode;
};

const SIGNER_AUTO_CLEAR_ACTIONS: ReadonlySet<SignerAction['type']> = new Set([
  'START_RECORDING',
  'CANCEL',
  'RESET',
  'ANSWER',
]);

export const SignerSessionProvider = ({ children }: SignerSessionProviderProps) => {
  const { state, dispatch: rawDispatch } = useSignerFlow();
  const [lastResult, setLastResult] = useState<SpeechToSignResult | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const dispatch = useCallback<SignerDispatch>(
    (action) => {
      if (SIGNER_AUTO_CLEAR_ACTIONS.has(action.type)) {
        setErrorMessage(null);
      }
      rawDispatch(action);
    },
    [rawDispatch],
  );

  const handleMessage = useCallback(
    (msg: SignerIncomingMessage) => {
      switch (msg.type) {
        case 'speech_to_sign_result':
          setLastResult({
            source: msg.source,
            korean: msg.korean,
            glosses: msg.glosses,
            gloss_str: msg.gloss_str,
            keypoint_sequence: msg.keypoint_sequence,
          });
          dispatch({ type: 'RECEIVE_REPLY' });
          break;
        case 'peer_unavailable':
          setErrorMessage(msg.message);
          setLastResult(null);
          dispatch({ type: 'RESET' });
          break;
        case 'error':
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
    SignerIncomingMessage,
    SignerOutgoingMessage
  >({
    path: '/ws/signer',
    onMessage: handleMessage,
  });

  const clearError = useCallback(() => setErrorMessage(null), []);

  const sendKeypoints = useCallback(
    (frames: SignerFrame[]) => {
      send({ type: 'signer_keypoints', frames });
      dispatch({ type: 'STOP_RECORDING' });
    },
    [send, dispatch],
  );

  const value = useMemo<SignerSessionValue>(
    () => ({
      state,
      dispatch,
      readyState,
      peerConnected,
      lastResult,
      errorMessage,
      clearError,
      sendKeypoints,
    }),
    [
      state,
      dispatch,
      readyState,
      peerConnected,
      lastResult,
      errorMessage,
      clearError,
      sendKeypoints,
    ],
  );

  return <SignerSessionContext.Provider value={value}>{children}</SignerSessionContext.Provider>;
};
