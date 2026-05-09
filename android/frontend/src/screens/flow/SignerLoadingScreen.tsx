import { useEffect } from 'react';

import { PageLayout } from '@/components/PageLayout';
import { Spinner } from '@/components/Spinner';
import { fetchMockSignToSpeech } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import { useHaptic } from '@/hooks/useHaptic';

// 농인 발화(수어) → 청인 응답 대기 중. 응답 수신 시 hearing_result로 전환.
// 카피는 농인 holder 시점 글로스 톤. 평문 원본 ↔ 글로스 매핑:
//   "답변을 기다리고 있어요" → "답변\n기다림"
export const SignerLoadingScreen = () => {
  const { dispatch, setLastSignToSpeech } = useFlow();
  const haptic = useHaptic();

  useEffect(() => {
    let cancelled = false;
    fetchMockSignToSpeech(0).then((result) => {
      if (cancelled) return;
      setLastSignToSpeech(result);
      haptic.success();
      dispatch({ type: 'RECEIVE_REPLY' });
    });
    return () => {
      cancelled = true;
    };
  }, [dispatch, haptic, setLastSignToSpeech]);

  return (
    <PageLayout>
      <Spinner tone="signer" label={'답변\n기다림'} />
    </PageLayout>
  );
};
