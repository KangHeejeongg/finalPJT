package com.ssafy.backend.domain.translation.client.fastapi;

import com.ssafy.backend.domain.translation.client.fastapi.request.FastApiInferenceRequest;
import com.ssafy.backend.domain.translation.client.fastapi.response.Sign2SpeechResponse;
import com.ssafy.backend.domain.translation.exception.Sign2SpeechErrorCode;
import com.ssafy.backend.domain.translation.exception.Sign2SpeechException;
import com.ssafy.backend.domain.translation.service.response.OpenPoseFrameServiceResponse;
import java.util.List;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatusCode;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;

@Component
@Slf4j
@RequiredArgsConstructor
public class TranslationClient {

    private final RestClient.Builder restClientBuilder; // RestClient builder. base url 등을 붙여 실제 client 생성할 때 사용됨
    private final TranslationProperties properties; // fast api 주소와 sign2speech 경로 같은 외부 설정 값을 담는 설정 객체

    public Sign2SpeechResponse sign2speech(int fps, List<OpenPoseFrameServiceResponse> frames) {
        FastApiInferenceRequest request = FastApiInferenceRequest.from(fps, frames);
        RestClient restClient = restClientBuilder.baseUrl(properties.getBaseUrl()).build(); // 설정 파일의 base-url 을 사용해 fast api 호출용 RestClient 인스턴스 생성

        try {
            return restClient.post() // post 요청 보냄
                    .uri(properties.getSign2speechPath()) // sign2speech 경로 설정
                    .body(request)  // 요청 본문 설정
                    .retrieve() // 실제 post 요청 blocking
                    .onStatus(HttpStatusCode::is4xxClientError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI sign2speech 호출 중 클라이언트 오류가 발생했습니다. status={}",
                                clientResponse.getStatusCode().value());
                        throw toClientException(clientResponse.getStatusCode()); // 4xx error 변환
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI sign2speech 호출 중 외부 서버 오류가 발생했습니다. status={}",
                                clientResponse.getStatusCode().value());
                        throw new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_SERVER_ERROR); // 5xx error 변환
                    })
                    .body(Sign2SpeechResponse.class); // 정상 응답시 json 을 Sign2SpeechResponse 로 변환
        } catch (ResourceAccessException exception) {
            log.error("FastAPI sign2speech 서버 연결에 실패했습니다. message={}", exception.getMessage(), exception);
            throw new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_CONNECTION_FAILED);
        }
    }

    private Sign2SpeechException toClientException(HttpStatusCode statusCode) {
        // 400은 요청 데이터 형식이 잘못된 경우다.
        if (statusCode.value() == 400) {
            return new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_BAD_REQUEST);
        }
        // 401, 403은 인증/인가 실패로 본다.
        if (statusCode.value() == 401 || statusCode.value() == 403) {
            return new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_UNAUTHORIZED);
        }
        // 404는 FastAPI 경로가 없거나 잘못 호출된 경우다.
        if (statusCode.value() == 404) {
            return new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_NOT_FOUND);
        }
        // 그 외 4xx는 상세 분류하지 않고 서버 호출 실패로 처리한다.
        return new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_SERVER_ERROR);
    }
}
