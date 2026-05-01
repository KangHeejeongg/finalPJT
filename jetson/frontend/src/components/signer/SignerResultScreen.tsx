import { Fragment, useState } from 'react';

import { useSigner } from '@/hooks/useSigner';

import type { SignerDispatch } from '../../hooks/useSignerFlow';
import { useSignerSession } from '../../hooks/useSignerSession';
import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { AvatarVideoPlayer } from '../shared/AvatarVideoPlayer';
import { SignerAvatarStage } from './SignerAvatarStage';
import { SignerSpeedPills } from './SignerSpeedPills';

type Props = { dispatch: SignerDispatch };

export const SignerResultScreen = ({ dispatch }: Props) => {
  const { lastResult } = useSignerSession();
  const { playbackSpeed } = useSigner();
  const [replayNonce, setReplayNonce] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);

  const glosses = lastResult?.glosses ?? [];
  const keypointSequence = lastResult?.keypoint_sequence;
  // 농인 화면에는 korean 평문을 노출하지 않고 글로스만 표시

  const handleReplay = () => {
    if (isPlaying) return;
    setReplayNonce((n) => n + 1);
    dispatch({ type: 'REPLAY' });
  };

  // AvatarVideoPlayer가 rAF 첫 tick / 마지막 tick에서 호출 — 부모는 콜백으로만 isPlaying 추적
  const handlePlay = () => setIsPlaying(true);
  const handleEnded = () => setIsPlaying(false);

  return (
    <div className="flex h-full flex-col">
      <div className="bg-surface-page flex flex-1 items-center justify-center gap-7 overflow-hidden px-6 py-2.5">
        <div className="flex flex-col items-center gap-2">
          <div className="aspect-[290/340] h-full max-h-[340px] flex-shrink-0">
            <SignerAvatarStage>
              <AvatarVideoPlayer
                keypointSequence={keypointSequence}
                playbackSpeed={playbackSpeed}
                replayNonce={replayNonce}
                onPlay={handlePlay}
                onEnded={handleEnded}
                // renderFrame: AI 팀 three.js AvatarRenderer 연결 시 추가 예정
              />
            </SignerAvatarStage>
          </div>
          <SignerSpeedPills />
        </div>
        <div className="flex max-w-[260px] flex-col gap-2.5">
          <div className="text-signer-action-hover text-xs tracking-wider uppercase">
            직원이 보낸 내용
          </div>
          {glosses.length > 0 ? (
            <div className="flex flex-wrap items-center gap-2">
              {glosses.map((gloss, i) => (
                <Fragment key={`${gloss}-${i}`}>
                  {i > 0 && <span className="text-signer-action text-sm">/</span>}
                  <span className="bg-surface-screen border-signer-bg text-signer-action-hover rounded-md border px-3.5 py-1.5 text-xl font-semibold">
                    {gloss}
                  </span>
                </Fragment>
              ))}
            </div>
          ) : (
            <div className="text-text-muted text-sm">(아직 도착한 결과가 없습니다)</div>
          )}
        </div>
      </div>

      <ActionBar layout="split">
        <ActionButton
          variant="neutral"
          className="w-full"
          onClick={handleReplay}
          disabled={isPlaying}
        >
          다시 보기
        </ActionButton>
        <ActionButton
          variant="signer"
          className="w-full"
          onClick={() => dispatch({ type: 'ANSWER' })}
        >
          답변하기
        </ActionButton>
      </ActionBar>
    </div>
  );
};
