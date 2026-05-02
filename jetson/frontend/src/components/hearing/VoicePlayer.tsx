import { useEffect, useRef, useState } from 'react';

import type { AudioPayload } from '@/types/ws';

type VoicePlayerProps = {
  audio: AudioPayload | null;
  playbackSpeed?: number;
  autoPlay?: boolean;
  replayNonce?: number;
};

const formatTime = (seconds: number) => {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, '0')}`;
};

// audio.url(상대 경로) → 절대 URL. WS base에서 ws→http로 변환해 같은 호스트의 정적 파일을 가리킨다.
const resolveAudioSrc = (relativeUrl: string): string | null => {
  const wsBase = import.meta.env.VITE_WS_BASE;
  if (!wsBase) {
    console.error('[VoicePlayer] VITE_WS_BASE 환경변수가 설정되어 있지 않음');
    return null;
  }
  const httpBase = wsBase.replace(/^ws/, 'http');
  return new URL(relativeUrl, httpBase).toString();
};

export const VoicePlayer = ({ audio, playbackSpeed = 1, autoPlay = false, replayNonce }: VoicePlayerProps) => {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  // 정적 파일 URL을 audio element src로 직접 할당
  useEffect(() => {
    const audioEl = audioRef.current;
    if (!audioEl || !audio) return;

    const src = resolveAudioSrc(audio.url);
    if (!src) return;
    audioEl.src = src;

    return () => {
      audioEl.removeAttribute('src');
      audioEl.load();
    };
  }, [audio]);

  useEffect(() => {
    const audioEl = audioRef.current;
    if (!audioEl || !audio || !autoPlay) return;
    void audioEl.play().catch(() => {});
  }, [audio, autoPlay]);

  const replayInitializedRef = useRef(false);
  useEffect(() => {
    if (!replayInitializedRef.current) {
      replayInitializedRef.current = true;
      return;
    }
    const audioEl = audioRef.current;
    if (!audioEl) return;
    audioEl.currentTime = 0;
    void audioEl.play().catch(() => {});
  }, [replayNonce]);

  // 재생/시간/duration 이벤트 리스너 등록 (브라우저 이벤트 콜백이라 set-state-in-effect 룰 통과)
  useEffect(() => {
    const audioEl = audioRef.current;
    if (!audioEl) return;

    const handlePlay = () => setPlaying(true);
    const handlePause = () => setPlaying(false);
    const handleTimeUpdate = () => setCurrentTime(audioEl.currentTime);
    const handleLoadedMetadata = () => setDuration(audioEl.duration);
    const handleEnded = () => {
      setPlaying(false);
      setCurrentTime(0);
    };

    audioEl.addEventListener('play', handlePlay);
    audioEl.addEventListener('pause', handlePause);
    audioEl.addEventListener('timeupdate', handleTimeUpdate);
    audioEl.addEventListener('loadedmetadata', handleLoadedMetadata);
    audioEl.addEventListener('ended', handleEnded);

    return () => {
      audioEl.removeEventListener('play', handlePlay);
      audioEl.removeEventListener('pause', handlePause);
      audioEl.removeEventListener('timeupdate', handleTimeUpdate);
      audioEl.removeEventListener('loadedmetadata', handleLoadedMetadata);
      audioEl.removeEventListener('ended', handleEnded);
    };
  }, []);

  // SpeedPills에서 변경한 재생속도 반영
  useEffect(() => {
    const audioEl = audioRef.current;
    if (!audioEl) return;
    audioEl.playbackRate = playbackSpeed;
  }, [playbackSpeed]);

  const progressPct = duration > 0 ? (currentTime / duration) * 100 : 0;
  const disabled = !audio;

  const togglePlay = () => {
    const audioEl = audioRef.current;
    if (!audioEl || !audio) return;
    if (playing) {
      audioEl.pause();
    } else {
      void audioEl.play();
    }
  };

  return (
    <div className="border-border-light bg-surface-screen flex items-center gap-2.5 rounded-md border px-3 py-2.5 shadow-[0_4px_12px_rgba(0,0,0,0.04)]">
      <audio ref={audioRef} preload="auto" />

      <button
        type="button"
        onClick={togglePlay}
        disabled={disabled}
        aria-label={playing ? '일시정지' : '재생'}
        className="bg-hearing-action flex size-7 flex-shrink-0 items-center justify-center rounded-full disabled:opacity-50"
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
          style={{ width: `${progressPct}%` }}
        />
      </div>

      <span className="text-text-secondary text-xs tabular-nums">
        {formatTime(currentTime)} / {formatTime(duration)}
      </span>
    </div>
  );
};
