// Spring API endpoints (가이드: android/frontend/.claude/backend-frontend-api-guide.md)
// FastAPI 직접 호출 금지 — Spring base URL만 사용
export const ENDPOINTS = {
  signToSpeech: '/api/translation/sign-to-speech',
  speechToSignAudio: '/api/translation/speech-to-sign/audio',
  speechToSignText: '/api/translation/speech-to-sign/text',
  audioAsset: (fileName: string) => `/api/assets/audio/${fileName}`,
} as const;
