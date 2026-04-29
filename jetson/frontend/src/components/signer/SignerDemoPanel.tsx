// ! 데모용 임시 패널. WebSocket 연동 후 삭제 예정.
import type { SignerAction, SignerDispatch, SignerState } from '../../hooks/useSignerFlow';

type SignerDemoPanelProps = {
  state: SignerState;
  dispatch: SignerDispatch;
};

const ALL_ACTIONS: SignerAction['type'][] = [
  'START_RECORDING',
  'STOP_RECORDING',
  'DELIVERED',
  'RECEIVE_REPLY',
  'REPLAY',
  'ANSWER',
  'CANCEL',
  'RESET',
];

export const SignerDemoPanel = ({ state, dispatch }: SignerDemoPanelProps) => {
  if (!import.meta.env.DEV) return null;

  return (
    <div className="border-border-default flex flex-wrap items-center gap-2 border-t bg-neutral-100 px-4 py-2 text-xs">
      <span className="text-text-muted font-semibold tracking-wider uppercase">
        DEMO · state={state}
      </span>
      {ALL_ACTIONS.map((type) => (
        <button
          key={type}
          type="button"
          onClick={() => dispatch({ type })}
          className="border-border-default bg-surface-screen text-text-secondary hover:bg-surface-page rounded-md border px-2 py-1"
        >
          {type}
        </button>
      ))}
    </div>
  );
};
