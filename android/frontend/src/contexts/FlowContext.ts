import { createContext } from 'react';

import type { FlowDispatch, FlowState } from './flowMachine';

export type FlowContextValue = {
  state: FlowState;
  dispatch: FlowDispatch;
};

export const FlowContext = createContext<FlowContextValue | null>(null);
