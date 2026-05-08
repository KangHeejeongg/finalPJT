// Spring API 호출 공통 wrapper.
// 가이드의 requestJson 패턴을 RN 환경에 맞춰 미러링.

import type { ApiResponse } from './types';

const BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? '';

if (!BASE_URL && __DEV__) {
  console.warn('[api] EXPO_PUBLIC_API_URL is empty. Set it in .env.local.');
}

export function buildUrl(path: string): string {
  return `${BASE_URL}${path}`;
}

// Spring 응답이 { code, message, data } 형태이고 SUCCESS일 때만 data를 풀어 반환.
// 그 외는 throw — 호출 측에서 try/catch.
export async function requestJson<T>(path: string, options?: RequestInit): Promise<T> {
  const url = buildUrl(path);
  const response = await fetch(url, options);
  const json = (await response.json()) as ApiResponse<T>;

  if (!response.ok || json.code !== 'SUCCESS' || json.data == null) {
    throw new Error(json.message || `API request failed: ${response.status}`);
  }

  return json.data;
}
