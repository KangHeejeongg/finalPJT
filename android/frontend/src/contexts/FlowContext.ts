import { createContext } from 'react';

import type { SignToSpeechResult, SpeechToSignResult } from '@/lib/api/types';

import type { FlowDispatch, FlowState } from './flowMachine';

export type FlowContextValue = {
  state: FlowState;
  dispatch: FlowDispatch;
  lastSpeechToSign: SpeechToSignResult | null;
  lastSignToSpeech: SignToSpeechResult | null;
  setLastSpeechToSign: (r: SpeechToSignResult) => void;
  setLastSignToSpeech: (r: SignToSpeechResult) => void;
};

export const FlowContext = createContext<FlowContextValue | null>(null);
