import { useEffect, useState } from 'react';

import type { HearingDispatch } from '@/hooks/useHearingFlow';

import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { Waveform } from './Waveform';

type HearingSpeakingScreenProps = {
  dispatch: HearingDispatch;
};

const formatTime = (total: number) => {
  const m = String(Math.floor(total / 60)).padStart(2, '0');
  const s = String(total % 60).padStart(2, '0');
  return `${m}:${s}`;
};

export const HearingSpeakingScreen = ({ dispatch }: HearingSpeakingScreenProps) => {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, []);
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-1 flex-col gap-2.5 overflow-auto px-4 py-3.5">
        <div className="text-text-muted text-xs tracking-wider uppercase">음성 인식</div>

        <div className="bg-hearing-bg flex flex-col gap-2.5 rounded-xl px-4 py-3.5">
          <div className="flex items-center gap-1.5">
            <div className="h-2 w-2 rounded-full bg-red-500" />
            <span className="text-hearing-action-hover text-base font-semibold tabular-nums">
              녹음 중 · {formatTime(seconds)}
            </span>
          </div>

          <Waveform />

          <div className="text-hearing-action-hover text-base leading-relaxed">
            인식 중 : <strong>예시 문장 어쩌구</strong>
          </div>
        </div>
      </div>

      <ActionBar layout="split-1-2">
        <ActionButton
          variant="neutral"
          className="w-full"
          onClick={() => dispatch({ type: 'CANCEL' })}
        >
          취소
        </ActionButton>
        <ActionButton
          variant="hearing"
          className="w-full"
          onClick={() => dispatch({ type: 'STOP_RECORDING' })}
        >
          녹음 종료 →
        </ActionButton>
      </ActionBar>
    </div>
  );
};
