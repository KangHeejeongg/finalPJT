import { useCallback, useEffect, useRef, useState } from 'react';

export type MicrophoneStatus = 'idle' | 'requesting' | 'ready' | 'denied' | 'error';

type UseMicrophoneResult = {
  status: MicrophoneStatus;
  errorMessage: string | null;
  requestPermission: () => Promise<MediaStream | null>;
  releaseStream: () => void;
};

export const useMicrophone = (): UseMicrophoneResult => {
  const [status, setStatus] = useState<MicrophoneStatus>('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const releaseStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setStatus('idle');
  }, []);

  const requestPermission = useCallback(async (): Promise<MediaStream | null> => {
    if (streamRef.current) return streamRef.current;

    setStatus('requesting');
    setErrorMessage(null);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      setStatus('ready');
      return stream;
    } catch (err) {
      const error = err as DOMException;
      if (error.name === 'NotAllowedError' || error.name === 'PermissionDeniedError') {
        setStatus('denied');
        setErrorMessage('마이크 권한이 거부되었습니다. 브라우저 설정에서 허용해주세요');
      } else if (error.name === 'NotFoundError') {
        setStatus('error');
        setErrorMessage('사용 가능한 마이크가 없습니다');
      } else {
        setStatus('error');
        setErrorMessage(`마이크를 사용할 수 없습니다: ${error.message}`);
      }
      return null;
    }
  }, []);

  // 언마운트 시 stream 정리
  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
    };
  }, []);

  return { status, errorMessage, requestPermission, releaseStream };
};
