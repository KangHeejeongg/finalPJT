import { ReactNode, useMemo, useReducer, useState } from 'react';

import type { SignToSpeechResult, SpeechToSignResult } from '@/lib/api/types';

import { FlowContext, FlowContextValue } from './FlowContext';
import { FlowEntry, flowReducer, initialStateFor } from './flowMachine';

type Props = {
  entry: FlowEntry;
  children: ReactNode;
};

export const FlowProvider = ({ entry, children }: Props) => {
  const [state, dispatch] = useReducer(flowReducer, entry, initialStateFor);
  const [lastSpeechToSign, setLastSpeechToSign] = useState<SpeechToSignResult | null>(null);
  const [lastSignToSpeech, setLastSignToSpeech] = useState<SignToSpeechResult | null>(null);

  const value = useMemo<FlowContextValue>(
    () => ({
      state,
      dispatch,
      lastSpeechToSign,
      lastSignToSpeech,
      setLastSpeechToSign,
      setLastSignToSpeech,
    }),
    [state, lastSpeechToSign, lastSignToSpeech],
  );

  return <FlowContext.Provider value={value}>{children}</FlowContext.Provider>;
};
