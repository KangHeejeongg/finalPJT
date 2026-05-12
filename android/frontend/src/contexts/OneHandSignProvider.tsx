import { ReactNode, useCallback, useMemo, useRef, useState } from 'react';

import type { SignerFrame } from '@/lib/api/types';

import {
  OneHandSignContext,
  OneHandSignContextValue,
  OneHandSignStatus,
} from './OneHandSignContext';

type Props = {
  children: ReactNode;
};

export const OneHandSignProvider = ({ children }: Props) => {
  const [frames, setFrames] = useState<SignerFrame[] | null>(null);
  const [videoUri, setVideoUriState] = useState<string | null>(null);
  const [gloss, setGloss] = useState('');
  const [status, setStatus] = useState<OneHandSignStatus>('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // C6에서 mp4 cleanup 시 사용 — 새 uri를 set할 때 직전 uri는 삭제 대상
  const previousUriRef = useRef<string | null>(null);

  const setVideoUri = useCallback((uri: string | null) => {
    previousUriRef.current = uri;
    setVideoUriState(uri);
  }, []);

  const reset = useCallback(() => {
    setFrames(null);
    setVideoUriState(null);
    previousUriRef.current = null;
    setGloss('');
    setStatus('idle');
    setErrorMessage(null);
  }, []);

  const value = useMemo<OneHandSignContextValue>(
    () => ({
      frames,
      setFrames,
      videoUri,
      setVideoUri,
      gloss,
      setGloss,
      status,
      setStatus,
      errorMessage,
      setErrorMessage,
      reset,
    }),
    [frames, videoUri, setVideoUri, gloss, status, errorMessage, reset],
  );

  return <OneHandSignContext.Provider value={value}>{children}</OneHandSignContext.Provider>;
};
