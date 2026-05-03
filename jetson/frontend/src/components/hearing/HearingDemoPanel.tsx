// ! 데모용 임시 패널. 수어 인식 결과 표시 구현 후 삭제할 예정임!!
import { useState } from 'react';

import { useHearingSession } from '@/hooks/useHearingSession';

import type { HearingAction, HearingDispatch, HearingState } from '../../hooks/useHearingFlow';

type HearingDemoPanelProps = {
  state: HearingState;
  dispatch: HearingDispatch;
};

const ALL_ACTIONS: HearingAction['type'][] = [
  'START_RECORDING',
  'STOP_RECORDING',
  'DELIVERED',
  'RECEIVE_REPLY',
  'REPLAY',
  'ANSWER',
  'CANCEL',
  'RESET',
];

export const HearingDemoPanel = ({ state, dispatch }: HearingDemoPanelProps) => {
  const { sendText } = useHearingSession();
  const [draft, setDraft] = useState('');

  if (!import.meta.env.DEV) return null;

  // sendText는 STOP_RECORDING을 dispatch → speaking에서만 의미 있음. 그 외 상태에서
  // 호출하면 WS만 나가고 화면 상태가 안 바뀌어 타임아웃 모달이 뜨므로 차단.
  const canSubmit = state === 'speaking' && draft.trim().length > 0;

  const submit = () => {
    if (!canSubmit) return;
    sendText(draft.trim());
    setDraft('');
  };

  return (
    <div className="border-border-default flex flex-col gap-2 border-t bg-neutral-100 px-4 py-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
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
      <div className="flex items-center gap-2">
        <span className="text-text-muted whitespace-nowrap">STT 대체 입력</span>
        <input
          type="text"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            // 한글 IME 조합 중 Enter는 무시
            if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
          placeholder={
            state === 'speaking' ? '문장 입력 후 Enter' : 'START_RECORDING 후 입력 가능'
          }
          disabled={state !== 'speaking'}
          className="border-border-default bg-surface-screen flex-1 rounded-md border px-2 py-1 disabled:opacity-50"
        />
        <button
          type="button"
          onClick={submit}
          disabled={!canSubmit}
          className="border-border-default bg-surface-screen text-text-secondary hover:bg-surface-page rounded-md border px-2 py-1 disabled:cursor-not-allowed disabled:opacity-50"
        >
          전송
        </button>
      </div>
    </div>
  );
};
