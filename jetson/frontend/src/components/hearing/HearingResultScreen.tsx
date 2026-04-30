import { useState } from 'react';

import { useHearing } from '@/hooks/useHearing';
import type { HearingDispatch } from '@/hooks/useHearingFlow';
import { useHearingSession } from '@/hooks/useHearingSession';

import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { SpeedPills } from './SpeedPills';
import { VoicePlayer } from './VoicePlayer';

type HearingResultScreenProps = {
  dispatch: HearingDispatch;
};

export const HearingResultScreen = ({ dispatch }: HearingResultScreenProps) => {
  const { ttsEnabled, playbackSpeed } = useHearing();
  const { lastResult } = useHearingSession();
  const [replayNonce, setReplayNonce] = useState(0);

  const korean = lastResult?.korean ?? '(아직 도착한 결과가 없습니다)';
  const glosses = lastResult?.glosses ?? [];
  const audio = lastResult?.audio ?? null;

  const handleReplay = () => {
    setReplayNonce((n) => n + 1);
    dispatch({ type: 'REPLAY' });
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-1 flex-col gap-2.5 overflow-auto px-4 py-3.5">
        <div className="text-text-muted text-xs tracking-wider uppercase">
          고객 수어 → 평문 변환 결과
        </div>

        <div className="bg-surface-screen border-hearing-bg flex flex-col items-center gap-1.5 rounded-xl border px-4 py-3 text-center shadow-[0_4px_12px_rgba(0,0,0,0.04)]">
          <div className="text-text-primary text-xl leading-snug font-medium">{korean}</div>
          {glosses.length > 0 && (
            <div className="flex flex-wrap items-center justify-center gap-1">
              {glosses.map((gloss, idx) => (
                <span
                  key={`${gloss}-${idx}`}
                  className="border-border-default text-text-secondary rounded-full border bg-neutral-50 px-2 py-0.5 text-xs"
                >
                  {gloss}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="text-text-muted text-xs tracking-wider uppercase">음성 재생 (TTS)</div>

        {ttsEnabled ? (
          <div className="flex flex-col gap-2">
            <VoicePlayer audio={audio} playbackSpeed={playbackSpeed} replayNonce={replayNonce} />
            <div className="flex justify-end">
              <SpeedPills />
            </div>
          </div>
        ) : (
          <div className="border-border-default text-text-muted flex items-center gap-1.5 rounded-md border border-dashed bg-neutral-50 px-3 py-2 text-xs">
            <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M3 4.5v3h2L8 10V2L5 4.5H3z"
                stroke="currentColor"
                strokeWidth="1.1"
                strokeLinejoin="round"
              />
            </svg>
            TTS가 꺼져 있습니다 — 평문으로만 확인해주세요
          </div>
        )}
      </div>

      <ActionBar layout="split">
        <ActionButton
          variant="neutral"
          className="w-full"
          onClick={handleReplay}
        >
          반복 재생
        </ActionButton>
        <ActionButton
          variant="hearing"
          className="w-full"
          onClick={() => dispatch({ type: 'ANSWER' })}
        >
          답변하기 →
        </ActionButton>
      </ActionBar>
    </div>
  );
};
