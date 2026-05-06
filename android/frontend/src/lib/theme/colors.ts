// Phase 5b에서 jetson global.css 정비된 토큰으로 매핑 예정.
// 현재 값은 임시 placeholder. 컴포넌트는 키만 참조하고 값은 5b에서 갱신.
export const colors = {
  background: '#FFFFFF',
  backgroundMuted: '#F5F5F5',

  text: '#111111',
  textMuted: '#666666',
  textInverse: '#FFFFFF',

  primary: '#000000',
  primaryForeground: '#FFFFFF',

  border: '#E5E5E5',
} as const;

export type ColorToken = keyof typeof colors;
