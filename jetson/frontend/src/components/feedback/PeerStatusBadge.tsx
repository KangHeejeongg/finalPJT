type PeerStatusBadgeProps = {
  peerConnected: boolean;
  peerLabel: string; // 청인이 보는 농인 = "고객", 농인이 보는 청인 = "직원"
};

export const PeerStatusBadge = ({ peerConnected, peerLabel }: PeerStatusBadgeProps) => {
  return (
    <span
      className={`rounded-pill inline-flex items-center gap-1.5 px-2.5 py-1 text-xs whitespace-nowrap ${
        peerConnected ? 'text-text-secondary' : 'text-text-muted'
      }`}
    >
      <span
        className={`rounded-pill h-1.5 w-1.5 ${
          peerConnected
            ? 'bg-[#6dc88a] shadow-[0_0_0_2px_rgba(109,200,138,0.18)]'
            : 'bg-neutral-300'
        }`}
      />
      {peerLabel} {peerConnected ? '연결됨' : '대기 중'}
    </span>
  );
};
