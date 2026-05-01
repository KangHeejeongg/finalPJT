type RecognitionErrorModalProps = {
  title: string;
  description: string;
  confirmLabel?: string;
  // 'hearing' | 'signer' — 확인 버튼 컬러 톤
  tone?: 'hearing' | 'signer';
  onConfirm: () => void;
};

const toneStyles: Record<'hearing' | 'signer', string> = {
  hearing: 'bg-hearing-action hover:bg-hearing-action-hover text-white',
  signer: 'bg-signer-action hover:bg-signer-action-hover text-white',
};

export const RecognitionErrorModal = ({
  title,
  description,
  confirmLabel = '확인',
  tone = 'hearing',
  onConfirm,
}: RecognitionErrorModalProps) => {
  return (
    <div
      className="absolute inset-0 z-10 flex items-center justify-center bg-black/40 px-6 backdrop-blur-[3px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="recognition-error-title"
    >
      <div className="bg-surface-screen flex w-full max-w-[320px] flex-col items-center gap-1.5 rounded-2xl px-6 pt-6 pb-4 text-center shadow-[0_24px_48px_rgba(0,0,0,0.22),0_4px_12px_rgba(0,0,0,0.08)]">
        <div className="mb-1.5 flex items-center justify-center">
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="11" fill="#D9525E" />
            <path
              d="M12 7v5.5M12 16v.5"
              stroke="#FFFFFF"
              strokeWidth="2.2"
              strokeLinecap="round"
            />
          </svg>
        </div>
        <div
          id="recognition-error-title"
          className="text-text-primary text-lg font-semibold tracking-tight"
        >
          {title}
        </div>
        <div className="text-text-secondary mb-3 text-sm leading-relaxed whitespace-pre-line">
          {description}
        </div>
        <button
          type="button"
          onClick={onConfirm}
          className={`w-full rounded-md px-4 py-2.5 text-sm font-semibold transition-transform active:scale-[0.98] ${toneStyles[tone]}`}
        >
          {confirmLabel}
        </button>
      </div>
    </div>
  );
};
