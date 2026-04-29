import type { SignerState } from "@/hooks/useSignerFlow";

import { Badge } from "../feedback/Badge";

const stateConfig: Record<SignerState, { variant: 'idle' | 'signer' | 'done'; label: string }> = {
    idle: { variant: 'idle', label: '대기 중' },
    recording: { variant: 'signer', label: '수어 입력 중' },
    loading: { variant: 'signer', label: '전달 중' },
    delivered: { variant: 'done', label: '전달 완료' },
    result: { variant: 'signer', label: '청인 응답 수신' },
};

type SignerStateBadgeProps = {
    state: SignerState;
}

export const SignerStateBadge = ({ state }: SignerStateBadgeProps) => {
    const { variant, label } = stateConfig[state];
  return (
    <Badge variant={variant}>{label}</Badge>
  )
}
