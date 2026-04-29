import { useHearing } from '@/hooks/useHearing';
import type { HearingDispatch } from '@/hooks/useHearingFlow';

import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { SpeedPills } from './SpeedPills';
import { VoicePlayer } from './VoicePlayer';

type HearingResultScreenProps = {
  dispatch: HearingDispatch;
};

export const HearingResultScreen = ({ dispatch }: HearingResultScreenProps) => {
  const { ttsEnabled } = useHearing();

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-1 flex-col gap-2.5 overflow-auto px-4 py-3.5">
        <div className="text-text-muted text-xs tracking-wider uppercase">
          고객 수어 → 평문 변환 결과
        </div>

        <div className="bg-surface-screen border-hearing-bg flex flex-col items-center gap-1.5 rounded-xl border px-4 py-3 text-center shadow-[0_4px_12px_rgba(0,0,0,0.04)]">
          <div className="text-text-primary text-xl leading-snug font-medium">
            필요한 서류가 무엇인가요?
          </div>
        </div>

        <div className="text-text-muted text-xs tracking-wider uppercase">음성 재생 (TTS)</div>

        {ttsEnabled ? (
          <div className="flex flex-col gap-2">
            <VoicePlayer />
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
          onClick={() => dispatch({ type: 'REPLAY' })}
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
