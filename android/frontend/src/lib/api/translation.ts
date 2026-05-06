import { ENDPOINTS } from '@/constants/api';

import { buildUrl, requestJson } from './client';
import type {
  RNFileInput,
  SignToSpeechRequest,
  SignToSpeechResult,
  SpeechToSignResult,
  SpeechToSignTextRequest,
} from './types';

// 텍스트 → 수어
export function speechToSignText(body: SpeechToSignTextRequest) {
  return requestJson<SpeechToSignResult>(ENDPOINTS.speechToSignText, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

// 음성(파일) → 수어 — multipart 업로드
// 가이드: Content-Type 직접 지정 X (FormData가 boundary 포함해서 알아서 처리)
export function speechToSignAudio(file: RNFileInput) {
  const formData = new FormData();
  formData.append('file', file as unknown as Blob);

  return requestJson<SpeechToSignResult>(ENDPOINTS.speechToSignAudio, {
    method: 'POST',
    body: formData,
  });
}

// 수어 좌표 → 음성
export function signToSpeech(body: SignToSpeechRequest) {
  return requestJson<SignToSpeechResult>(ENDPOINTS.signToSpeech, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

// 오디오 에셋 절대 URL (응답의 audio_url은 상대 경로)
export function audioAssetUrl(fileName: string): string {
  return buildUrl(ENDPOINTS.audioAsset(fileName));
}
