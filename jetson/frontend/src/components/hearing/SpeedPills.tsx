import type { PlaybackSpeed } from '@/contexts/HearingContext';
import { useHearing } from '@/hooks/useHearing';

const SPEEDS: readonly PlaybackSpeed[] = [0.5, 1, 1.5];

export const SpeedPills = () => {
  const { playbackSpeed, setPlaybackSpeed } = useHearing();

  return (
    <div>
      {SPEEDS.map((speed) => {
        const active = speed === playbackSpeed;
        return (
          <button
            key={speed}
            type="button"
            onClick={() => setPlaybackSpeed(speed)}
            aria-pressed={active}
            className={`rounded-md px-2 py-0.5 text-xs transition-colors ${
              active
                ? 'bg-hearing-action text-hearing-action-fg font-medium'
                : 'border-border-default text-text-secondary border bg-neutral-100'
            }`}
          >
            {speed}x
          </button>
        );
      })}
    </div>
  );
};
