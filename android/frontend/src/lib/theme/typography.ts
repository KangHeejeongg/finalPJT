// Android RN은 fontFamily 한 개 + fontWeight prop만으로 weight 매핑을 해주지 않아서
// weight마다 다른 fontFamily 명을 직접 지정해야 시스템 글꼴 폴백이 안 된다.
// (`useAppFonts.ts`에서 weight별 정적 .otf를 등록함)
export const fontFamily = {
  pretendard: 'Pretendard-Regular',
  pretendardMedium: 'Pretendard-Medium',
  pretendardSemibold: 'Pretendard-SemiBold',
  pretendardBold: 'Pretendard-Bold',
} as const;

export const fontWeight = {
  regular: '400',
  medium: '500',
  semibold: '600',
  bold: '700',
} as const;

export const fontSize = {
  xs: 12,
  sm: 14,
  base: 16,
  lg: 18,
  xl: 20,
  '2xl': 24,
  '3xl': 30,
  '4xl': 36,
} as const;

export const lineHeight = {
  xs: 16,
  sm: 20,
  base: 24,
  lg: 26,
  xl: 28,
  '2xl': 32,
  '3xl': 38,
  '4xl': 44,
} as const;
