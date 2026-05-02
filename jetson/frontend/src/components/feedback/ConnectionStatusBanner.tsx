import { useEffect, useState } from 'react';

import type { ReadyState } from '@/hooks/useWebSocket';

type ConnectionStatusBannerProps = {
  readyState: ReadyState;
  // 끊김 노출 임계 (ms). 잠깐 깜빡이는 건 무시. 기본 2000ms
  delayMs?: number;
};

export const ConnectionStatusBanner = ({
  readyState,
  delayMs = 2000,
}: ConnectionStatusBannerProps) => {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (readyState === 'open') {
      // 연결 복구 시 즉시 배너 숨김 — 외부 readyState 변화에 따른 시각 동기화이므로 의도된 set
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setVisible(false);
      return;
    }
    let cancelled = false;
    const id = window.setTimeout(() => {
      if (!cancelled) setVisible(true);
    }, delayMs);
    return () => {
      cancelled = true;
      window.clearTimeout(id);
    };
  }, [readyState, delayMs]);

  if (!visible) return null;

  return (
    <div
      className="border-border-default bg-neutral-100 text-text-primary flex items-center gap-2.5 rounded-md border px-3 py-2.5 text-sm"
      role="status"
      aria-live="polite"
    >
      <div className="size-2 flex-shrink-0 animate-pulse rounded-full bg-amber-500" />
      <span>지금 연결을 다시 시도하고 있어요...</span>
    </div>
  );
};
