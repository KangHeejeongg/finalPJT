import { Fragment, useState } from 'react';

import { useSigner } from '@/hooks/useSigner';

import type { SignerDispatch } from '../../hooks/useSignerFlow';
import { useSignerSession } from '../../hooks/useSignerSession';
import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { AvatarVideoPlayer } from '../shared/AvatarVideoPlayer';
import { SignerAvatarStage } from './SignerAvatarStage';
import { SignerSpeedPills } from './SignerSpeedPills';

// 농인 가독성을 위해 UI 카피는 글로스 형태로 작성.
// 평문 원본 ↔ 글로스 매핑:
//   - 라벨: '직원이 보낸 내용' → '직원 보낸 내용'
//   - 빈상태: '(아직 도착한 결과가 없습니다)' → '(결과 없음)'

type Props = { dispatch: SignerDispatch };

export const SignerResultScreen = ({ dispatch }: Props) => {
  const { lastResult } = useSignerSession();
  const { playbackSpeed } = useSigner();
  const [replayNonce, setReplayNonce] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);

  const glosses = lastResult?.glosses ?? [];
  // keypoint_payload는 형식이 미확정 — 더미는 { type: 'signer_keypoints', frames: SignerFrame[] } 모양.
  // AvatarVideoPlayer는 길이만 사용하므로 frames 배열만 있으면 rAF 루프가 동작해 다시 보기 버튼이 살아난다.
  // 실제 아바타 렌더링은 AI 팀이 renderFrame 콜백 추가하면 그때부터 노출.
  const framesRaw = (lastResult?.keypoint_payload as { frames?: unknown } | undefined)?.frames;
  const keypointSequence = Array.isArray(framesRaw) && framesRaw.length > 0 ? framesRaw : undefined;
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
      <div className="grid flex-1 grid-cols-2 items-stretch gap-6 overflow-hidden px-6 py-4">
        <div className="flex min-h-0 min-w-0 flex-col items-center justify-center gap-3">
          <div className="min-h-0 w-full flex-1">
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
        <div className="flex min-w-0 flex-col justify-center gap-5 overflow-y-auto">
          <div className="text-signer-action-hover text-2xl font-medium tracking-wider uppercase">
            직원 보낸 내용
          </div>
          {glosses.length > 0 ? (
            <div className="flex flex-wrap items-center gap-4">
              {glosses.map((gloss, i) => (
                <Fragment key={`${gloss}-${i}`}>
                  {i > 0 && <span className="text-signer-action text-3xl">/</span>}
                  <span className="bg-surface-screen border-signer-bg text-signer-action-hover rounded-lg border px-6 py-3.5 text-3xl font-semibold leading-tight">
                    {gloss}
                  </span>
                </Fragment>
              ))}
            </div>
          ) : (
            <div className="text-text-muted text-3xl">(결과 없음)</div>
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
