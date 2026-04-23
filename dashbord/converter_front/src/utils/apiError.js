const STATUS_MESSAGES = {
  400: '잘못된 요청입니다',
  401: '인증이 필요합니다',
  403: '접근 권한이 없습니다',
  404: '요청한 리소스를 찾을 수 없습니다',
  500: '서버 내부 오류가 발생했습니다',
  502: 'FastAPI 서버 오류가 발생했습니다',
  503: 'FastAPI 서버에 연결할 수 없습니다',
};

/**
 * fetch Response가 ok가 아닐 때 에러 메시지를 추출한다.
 * 백엔드 ErrorResponse({ status, code, message })를 우선 파싱하고,
 * 실패 시 상태 코드 기반 한국어 메시지로 폴백한다.
 */
export async function extractErrorMessage(res) {
  try {
    const body = await res.json();
    if (body?.message) return body.message;
  } catch {
    // JSON 파싱 실패 — 폴백으로 진행
  }
  return STATUS_MESSAGES[res.status] ?? `서버 오류가 발생했습니다 (${res.status})`;
}

/** fetch 자체가 throw한 네트워크 오류(TypeError 등)를 한국어로 변환한다. */
export function extractNetworkErrorMessage(err) {
  if (err?.message?.includes('Failed to fetch')) return '서버에 연결할 수 없습니다';
  return err?.message ?? '알 수 없는 오류가 발생했습니다';
}
