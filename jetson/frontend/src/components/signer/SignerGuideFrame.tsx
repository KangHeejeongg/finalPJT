/**
 * 농인 수어 녹화 화면의 상반신 실루엣 가이드.
 * 와이어프레임 cam-silhouette 대응: 머리 타원 + 어깨 곡선 (점선).
 * 카메라 풀스크린 위에 absolute로 오버레이하는 용도.
 */
export const SignerGuideFrame = () => (
  <svg
    className="pointer-events-none absolute top-1/2 left-1/2 h-[92%] w-[42%] -translate-x-1/2 -translate-y-1/2 opacity-75"
    viewBox="0 0 200 280"
    preserveAspectRatio="xMidYMid meet"
    fill="none"
    aria-hidden="true"
  >
    <ellipse
      cx="100"
      cy="78"
      rx="42"
      ry="44"
      stroke="var(--color-signer-border)"
      strokeWidth="2"
      strokeDasharray="6 5"
      strokeLinecap="round"
    />
    <path
      d="M0 280 C4 188, 38 150, 100 146 C162 150, 196 188, 200 280"
      stroke="var(--color-signer-border)"
      strokeWidth="2"
      strokeDasharray="6 5"
      strokeLinecap="round"
    />
  </svg>
);
