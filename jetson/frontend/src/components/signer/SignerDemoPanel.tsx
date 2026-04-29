// ! 데모용 임시 패널. WebSocket 연동 후 삭제 예정.
// 상태 가드를 우회해 자유 점프할 수 있도록 JUMP_TO 액션을 사용.
import type { SignerDispatch, SignerState } from '../../hooks/useSignerFlow';

type SignerDemoPanelProps = {
  state: SignerState;
  dispatch: SignerDispatch;
};

const ALL_STATES: SignerState[] = ['idle', 'recording', 'loading', 'delivered', 'result'];

export const SignerDemoPanel = ({ state, dispatch }: SignerDemoPanelProps) => {
  if (!import.meta.env.DEV) return null;

  return (
    <div className="border-border-default flex flex-wrap items-center gap-2 border-t bg-neutral-100 px-4 py-2 text-xs">
      <span className="text-text-muted font-semibold tracking-wider uppercase">
        DEMO · state={state}
      </span>
      {ALL_STATES.map((target) => {
        const isActive = state === target;
        return (
          <button
            key={target}
            type="button"
            onClick={() => dispatch({ type: 'JUMP_TO', target })}
            className={
              isActive
                ? 'border-signer-action bg-signer-bg text-signer-action-hover rounded-md border px-2 py-1 font-semibold'
                : 'border-border-default bg-surface-screen text-text-secondary hover:bg-surface-page rounded-md border px-2 py-1'
            }
          >
            {target}
          </button>
        );
      })}
    </div>
  );
};
