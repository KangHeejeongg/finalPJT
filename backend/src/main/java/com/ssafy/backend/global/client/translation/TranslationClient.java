package com.ssafy.backend.global.client.translation;

import com.ssafy.backend.global.client.translation.exception.TranslationClientErrorCode;
import com.ssafy.backend.global.client.translation.exception.TranslationClientException;
import com.ssafy.backend.global.client.translation.request.Sign2SpeechRequest;
import com.ssafy.backend.global.client.translation.response.AudioAssetResponse;
import com.ssafy.backend.global.client.translation.response.Sign2SpeechResponse;
import lombok.NonNull;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.http.HttpStatusCode;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;

@Component
@Slf4j
@RequiredArgsConstructor
public class TranslationClient {

    private final RestClient.Builder restClientBuilder;
    private final TranslationProperties properties;

    public Sign2SpeechResponse sign2speech(Sign2SpeechRequest request) {
        RestClient restClient = restClientBuilder.baseUrl(properties.getBaseUrl()).build();

        try {
            return restClient.post()
                    .uri(properties.getSign2speechPath())
                    .body(request)
                    .retrieve()
                    .onStatus(HttpStatusCode::is4xxClientError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI sign2speech 호출 중 클라이언트 오류가 발생했습니다. status={}",
                                clientResponse.getStatusCode().value());
                        throw toClientException(clientResponse.getStatusCode());
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI sign2speech 호출 중 외부 서버 오류가 발생했습니다. status={}",
                                clientResponse.getStatusCode().value());
                        throw new TranslationClientException(TranslationClientErrorCode.FASTAPI_SERVER_ERROR);
                    })
                    .body(Sign2SpeechResponse.class);
        } catch (ResourceAccessException exception) {
            log.error("FastAPI sign2speech 서버 연결에 실패했습니다. message={}", exception.getMessage(), exception);
            throw new TranslationClientException(TranslationClientErrorCode.FASTAPI_CONNECTION_FAILED);
        }
    }

    public AudioAssetResponse getAudioAsset(@NonNull String fileName) {
        RestClient restClient = restClientBuilder.baseUrl(properties.getBaseUrl()).build();

        try {
            ResponseEntity<byte[]> response = restClient.get()
                    .uri(properties.getAudioAssetPath() + "/{fileName}", fileName)
                    .retrieve()
                    .onStatus(HttpStatusCode::is4xxClientError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI audio asset 호출 중 클라이언트 오류가 발생했습니다. status={}, fileName={}",
                                clientResponse.getStatusCode().value(),
                                fileName);
                        throw toClientException(clientResponse.getStatusCode());
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI audio asset 호출 중 외부 서버 오류가 발생했습니다. status={}, fileName={}",
                                clientResponse.getStatusCode().value(),
                                fileName);
                        throw new TranslationClientException(TranslationClientErrorCode.FASTAPI_SERVER_ERROR);
                    })
                    .toEntity(byte[].class);

            return AudioAssetResponse.builder()
                    .body(response.getBody())
                    .contentType(response.getHeaders().getContentType() != null
                            ? response.getHeaders().getContentType().toString()
                            : null)
                    .contentLength(response.getHeaders().getContentLength() >= 0
                            ? response.getHeaders().getContentLength()
                            : null)
                    .build();
        } catch (ResourceAccessException exception) {
            log.error("FastAPI audio asset 서버 연결에 실패했습니다. message={}, fileName={}",
                    exception.getMessage(),
                    fileName,
                    exception);
            throw new TranslationClientException(TranslationClientErrorCode.FASTAPI_CONNECTION_FAILED);
        }
    }

    private TranslationClientException toClientException(HttpStatusCode statusCode) {
        if (statusCode.value() == 400) {
            return new TranslationClientException(TranslationClientErrorCode.FASTAPI_BAD_REQUEST);
        }
        if (statusCode.value() == 401 || statusCode.value() == 403) {
            return new TranslationClientException(TranslationClientErrorCode.FASTAPI_UNAUTHORIZED);
        }
        if (statusCode.value() == 404) {
            return new TranslationClientException(TranslationClientErrorCode.FASTAPI_NOT_FOUND);
        }
        return new TranslationClientException(TranslationClientErrorCode.FASTAPI_SERVER_ERROR);
    }
}
