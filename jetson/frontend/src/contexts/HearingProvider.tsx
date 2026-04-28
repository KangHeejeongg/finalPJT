import type { ReactNode } from 'react';
import { useCallback, useMemo, useState } from 'react';

import type { HearingContextValue } from './HearingContext';
import { HearingContext } from './HearingContext';

type HearingProviderProps = {
  children: ReactNode;
};

export const HearingProvider = ({ children }: HearingProviderProps) => {
  const [ttsEnabled, setTtsEnabled] = useState(true);

  const toggleTts = useCallback(() => {
    setTtsEnabled((prev) => !prev);
  }, []);

  const value = useMemo<HearingContextValue>(
    () => ({ ttsEnabled, toggleTts }),
    [ttsEnabled, toggleTts],
  );

  return (
    <HearingContext.Provider value={value}>{children}</HearingContext.Provider>
  );
};
