// Spring API endpoints (가이드: .claude/mobile_api_spec.md §3)
// FastAPI 직접 호출 금지 — Spring base URL만 사용
export const ENDPOINTS = {
  signToSpeech: '/api/translation/sign-to-speech',
  speechToSign: '/api/translation/speech-to-sign',
  textToSign: '/api/translation/text-to-sign',
  audioAsset: (fileName: string) => `/api/assets/audio/${fileName}`,
} as const;
