import { useEffect } from 'react';

import { PageLayout } from '@/components/PageLayout';
import { Spinner } from '@/components/Spinner';
import { fetchMockSpeechToSign } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import { useHaptic } from '@/hooks/useHaptic';

export const HearingLoadingScreen = () => {
  const { dispatch, setLastSpeechToSign } = useFlow();
  const haptic = useHaptic();

  useEffect(() => {
    let cancelled = false;
    fetchMockSpeechToSign(0).then((result) => {
      if (cancelled) return;
      setLastSpeechToSign(result);
      haptic.success();
      dispatch({ type: 'RECEIVE_REPLY' });
    });
    return () => {
      cancelled = true;
    };
  }, [dispatch, haptic, setLastSpeechToSign]);

  return (
    <PageLayout>
      <Spinner tone="hearing" label="상대에게 전달하고 있어요" />
    </PageLayout>
  );
};
