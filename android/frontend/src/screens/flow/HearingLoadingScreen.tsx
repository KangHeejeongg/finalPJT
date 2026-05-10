import { useEffect, useRef } from 'react';

import { PageLayout } from '@/components/PageLayout';
import { Spinner } from '@/components/Spinner';
import { fetchMockSpeechToSign } from '@/dev/mock-data';
import { useFlow } from '@/hooks/useFlow';
import { useHaptic } from '@/hooks/useHaptic';
import { speechToSign } from '@/lib/api/translation';

export const HearingLoadingScreen = () => {
  const {
    dispatch,
    setLastSpeechToSign,
    pendingAudioFile,
    setPendingAudioFile,
    setNetworkErrorMessage,
  } = useFlow();
  const haptic = useHaptic();

  // mount 시점 file을 ref로 capture — setPendingAudioFile(null)이 의존성 변경으로
  // useEffect 재실행 시키지 않도록.
  const fileRef = useRef(pendingAudioFile);

  useEffect(() => {
    let cancelled = false;
    const file = fileRef.current;

    const run = async () => {
      try {
        // file 있으면 실 호출, null이면 DevJumpPanel jump 진입 → mock fallback
        const result = file
          ? await speechToSign(file)
          : await fetchMockSpeechToSign(0);
        if (cancelled) return;
        setLastSpeechToSign(result);
        if (file) setPendingAudioFile(null);
        haptic.success();
        dispatch({ type: 'RECEIVE_REPLY' });
      } catch (e) {
        if (cancelled) return;
        console.warn('[HearingLoading] speechToSign failed', e);
        if (file) setPendingAudioFile(null);
        // 정식 에러 분기(인식 실패 vs 네트워크)는 Stage 6. 여기선 일괄 toast + Idle 복귀.
        setNetworkErrorMessage('연결에 문제가 있어요. 다시 시도해주세요');
        dispatch({ type: 'JUMP_TO', target: 'hearing_idle' });
      }
    };
    void run();

    return () => {
      cancelled = true;
    };
  }, [setPendingAudioFile, setLastSpeechToSign, setNetworkErrorMessage, haptic, dispatch]);

  return (
    <PageLayout>
      <Spinner tone="hearing" label="상대에게 전달하고 있어요" />
    </PageLayout>
  );
};
