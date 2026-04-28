import { useHearing } from '@/hooks/useHearing';

export const TtsToggle = () => {
  const { ttsEnabled, toggleTts } = useHearing();

  return (
    <div className="text-text-secondary inline-flex items-center gap-1.5 text-xs select-none">
      <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
        <path
          d="M3 4.5v3h2L8 10V2L5 4.5H3z"
          stroke="currentColor"
          strokeWidth="1.1"
          strokeLinejoin="round"
        />
      </svg>
      <span className="tracking-wider">음성</span>
      <button
        type="button"
        role="switch"
        aria-checked={ttsEnabled}
        aria-label="TTS 토글"
        onClick={toggleTts}
        className={`rounded-pill relative h-4 w-7 border-0 p-0 transition-colors ${
          ttsEnabled ? 'bg-hearing-action' : 'bg-neutral-200'
        }`}
      >
        <span
          className={`rounded-pill bg-neutral-0 shadow-card absolute top-0.5 left-0.5 h-3 w-3 transition-transform ${
            ttsEnabled ? 'translate-x-3' : 'translate-x-0'
          }`}
        />
      </button>
    </div>
  );
};
