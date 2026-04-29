import { useState } from 'react';

// todo: 실오디오 연동 후 교체. 현재는 화면 구현만 함. (props로 audioUrl, duration 등 받을 자리)
const DUMMY_PROGRESS_PCT = 35;
const DUMMY_CURRENT = '0:01';
const DUMMY_DURATION = '0:03';

export const VoicePlayer = () => {
  const [playing, setPlaying] = useState(false);
  return (
    <div className="border-border-light bg-surface-screen flex items-center gap-2.5 rounded-md border px-3 py-2.5 shadow-[0_4px_12px_rgba(0,0,0,0.04)]">
      <button
        type="button"
        onClick={() => setPlaying((p) => !p)}
        aria-label={playing ? '일시정지' : '재생'}
        className="bg-hearing-action flex size-7 flex-shrink-0 items-center justify-center rounded-full"
      >
        {playing ? (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <rect x="2" y="1.5" width="2" height="7" fill="white" />
            <rect x="6" y="1.5" width="2" height="7" fill="white" />
          </svg>
        ) : (
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M2.5 1.5v7l6-3.5-6-3.5z" fill="white" />
          </svg>
        )}
      </button>

      <div className="h-[3px] flex-1 overflow-hidden rounded-sm bg-neutral-200">
        <div
          className="bg-hearing-action h-full rounded-sm"
          style={{ width: `${DUMMY_PROGRESS_PCT}%` }}
        />
      </div>

      <span className="text-text-secondary text-xs tabular-nums">
        {DUMMY_CURRENT} / {DUMMY_DURATION}
      </span>
    </div>
  );
};
