import { Fragment } from 'react';

import type { SignerDispatch } from '../../hooks/useSignerFlow';
import { ActionBar } from '../action/ActionBar';
import { ActionButton } from '../action/ActionButton';
import { SignerAvatarStage } from './SignerAvatarStage';

type Props = { dispatch: SignerDispatch };

const sampleGlosses = ['안녕', '무엇', '돕다'];
const sampleTag = '[의문]';

export const SignerResultScreen = ({ dispatch }: Props) => (
  <div className="flex h-full flex-col">
    <div className="bg-surface-page flex flex-1 items-center justify-center gap-7 overflow-hidden px-6 py-2.5">
      <div className="aspect-[290/340] h-full max-h-[340px] flex-shrink-0">
        <SignerAvatarStage />
      </div>
      <div className="flex max-w-[260px] flex-col gap-2.5">
        <div className="text-signer-action-hover text-xs tracking-wider uppercase">
          직원이 보낸 내용
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {sampleGlosses.map((gloss, i) => (
            <Fragment key={gloss}>
              {i > 0 && <span className="text-signer-action text-sm">/</span>}
              <span className="bg-surface-screen border-signer-bg text-signer-action-hover rounded-md border px-3.5 py-1.5 text-xl font-semibold">
                {gloss}
              </span>
            </Fragment>
          ))}
          <span className="bg-signer-bg text-signer-action-hover rounded-sm px-2.5 py-1 text-base">
            {sampleTag}
          </span>
        </div>
      </div>
    </div>

    <ActionBar layout="split">
      <ActionButton
        variant="neutral"
        className="w-full"
        onClick={() => dispatch({ type: 'REPLAY' })}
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
