import { createContext } from 'react';

import type {
  RNFileInput,
  SignToSpeechResult,
  SpeechToSignResult,
} from '@/lib/api/types';

import type { FlowDispatch, FlowState } from './flowMachine';

export type FlowContextValue = {
  state: FlowState;
  dispatch: FlowDispatch;
  lastSpeechToSign: SpeechToSignResult | null;
  lastSignToSpeech: SignToSpeechResult | null;
  setLastSpeechToSign: (r: SpeechToSignResult) => void;
  setLastSignToSpeech: (r: SignToSpeechResult) => void;
  // 청인이 녹음한 음성 파일을 HearingInput → HearingLoading으로 넘기는 store.
  // Loading mount 시 useEffect로 읽어 speechToSign multipart 호출 후 clear.
  pendingAudioFile: RNFileInput | null;
  setPendingAudioFile: (f: RNFileInput | null) => void;
  // 네트워크/통신 실패 시 NetworkErrorToast로 표시할 메시지.
  // 임시 처리 — 정식 분기(인식 실패 / timeout 분리)는 Stage 6.
  networkErrorMessage: string | null;
  setNetworkErrorMessage: (m: string | null) => void;
};

export const FlowContext = createContext<FlowContextValue | null>(null);
