const BAR_COUNT = 20;
const MIN_HEIGHT = 4;
const MAX_HEIGHT = 22;

const PLACEHOLDER: number[] = Array.from({ length: BAR_COUNT }, () => 0);

type WaveformProps = {
  data?: number[];
  // 오디오 연동 시 data?: Float32Array 추가
};

export const Waveform = ({ data }: WaveformProps) => {
  const values = data ?? PLACEHOLDER;

  return (
    <div className="bg-hearing-bg flex h-[28px] items-center gap-[2px] overflow-hidden rounded-md px-2">
      {values.map((v, i) => {
        const h = MIN_HEIGHT + (MAX_HEIGHT - MIN_HEIGHT) * v;
        return (
          <div
            key={i}
            className="bg-hearing-action w-[3px] flex-shrink-0 rounded-sm"
            style={{ height: `${h}px` }}
          />
        );
      })}
    </div>
  );
};
