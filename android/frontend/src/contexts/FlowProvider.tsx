import { ReactNode, useMemo, useReducer } from 'react';

import { FlowContext, FlowContextValue } from './FlowContext';
import { FlowEntry, flowReducer, initialStateFor } from './flowMachine';

type Props = {
  entry: FlowEntry;
  children: ReactNode;
};

export const FlowProvider = ({ entry, children }: Props) => {
  const [state, dispatch] = useReducer(flowReducer, entry, initialStateFor);
  const value = useMemo<FlowContextValue>(() => ({ state, dispatch }), [state]);

  return <FlowContext.Provider value={value}>{children}</FlowContext.Provider>;
};
