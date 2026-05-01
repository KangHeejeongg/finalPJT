import type { SignerPlaybackSpeed } from '@/contexts/SignerContext';
import { useSigner } from '@/hooks/useSigner';

const SPEEDS: readonly SignerPlaybackSpeed[] = [0.5, 1, 1.5];

export const SignerSpeedPills = () => {
  const { playbackSpeed, setPlaybackSpeed } = useSigner();

  return (
    <div className="flex items-center gap-1">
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
                ? 'bg-signer-action text-signer-action-fg font-medium'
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
