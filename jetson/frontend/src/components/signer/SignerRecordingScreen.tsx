import { useEffect, useState } from 'react';

import type { SignerDispatch } from '../../hooks/useSignerFlow';
import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { SignerGuideFrame } from './SignerGuideFrame';

type Props = { dispatch: SignerDispatch };

const formatTime = (total: number) => {
  const m = String(Math.floor(total / 60)).padStart(2, '0');
  const s = String(total % 60).padStart(2, '0');
  return `${m}:${s}`;
};

export const SignerRecordingScreen = ({ dispatch }: Props) => {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="flex h-full flex-col">
      <div className="relative flex flex-1 items-center justify-center overflow-hidden bg-[#1a1a18]">
        <SignerGuideFrame />

        <div className="rounded-pill text-signer-border absolute top-3.5 left-1/2 -translate-x-1/2 bg-black/40 px-3 py-1 text-xs tracking-wider whitespace-nowrap">
          수어 인식 중...
        </div>

        <div className="absolute top-2 right-2.5 flex items-center gap-1 rounded-md bg-black/60 px-2 py-0.5">
          <span className="rounded-pill size-1.5 bg-red-500" />
          <span className="text-xs tabular-nums text-[#f1efe8]">REC · {formatTime(seconds)}</span>
        </div>

        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-md bg-black/60 px-4 py-1.5 whitespace-nowrap">
          <span className="text-sm text-[#f1efe8]">
            손과 얼굴을 가이드라인 안에 맞춰주세요
          </span>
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
          variant="signer"
          className="w-full"
          onClick={() => dispatch({ type: 'STOP_RECORDING' })}
        >
          수어 완료 →
        </ActionButton>
      </ActionBar>
    </div>
  );
};
