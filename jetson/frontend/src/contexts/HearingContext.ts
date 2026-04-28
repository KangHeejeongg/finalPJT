import { createContext } from 'react';

export type HearingContextValue = {
  ttsEnabled: boolean;
  toggleTts: () => void;
  // To-do: playbackSpeed, setPlaybackSpeed
};

export const HearingContext = createContext<HearingContextValue | null>(null);
