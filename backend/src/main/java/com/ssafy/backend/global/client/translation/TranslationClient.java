package com.ssafy.backend.global.client.translation;

import com.ssafy.backend.global.client.translation.exception.TranslationClientErrorCode;
import com.ssafy.backend.global.client.translation.exception.TranslationClientException;
import com.ssafy.backend.global.client.translation.request.Sign2SpeechRequest;
import com.ssafy.backend.global.client.translation.response.AudioAssetResponse;
import com.ssafy.backend.global.client.translation.response.Sign2SpeechResponse;
import com.ssafy.backend.global.client.translation.response.Speech2SignResponse;
import java.io.ByteArrayInputStream;
import lombok.NonNull;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.io.InputStreamResource;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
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
                        log.error("FastAPI sign2speech client error. status={}",
                                clientResponse.getStatusCode().value());
                        throw toClientException(clientResponse.getStatusCode());
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI sign2speech server error. status={}",
                                clientResponse.getStatusCode().value());
                        throw new TranslationClientException(TranslationClientErrorCode.FASTAPI_SERVER_ERROR);
                    })
                    .body(Sign2SpeechResponse.class);
        } catch (ResourceAccessException exception) {
            log.error("FastAPI sign2speech connection failed. message={}", exception.getMessage(), exception);
            throw new TranslationClientException(TranslationClientErrorCode.FASTAPI_CONNECTION_FAILED);
        }
    }

    public Speech2SignResponse speech2sign(
            @NonNull String fileName,
            @NonNull String contentType, // MIME type, e.g. audio/webm
            @NonNull byte[] audioBytes
    ) {
        RestClient restClient = restClientBuilder.baseUrl(properties.getBaseUrl()).build();

        // multipart/form-data 요청의 각 파트를 담는 컨테이너
        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();

        // file 파트에 붙일 헤더
        HttpHeaders fileHeaders = new HttpHeaders();

        // file 파트의 Content-Type 지정
        fileHeaders.setContentType(MediaType.parseMediaType(contentType));

        // 파일 내용과 파트 헤더를 하나로 묶어 multipart body의 "file" 파트로 추가
        body.add("file", new HttpEntity<>(new NamedByteArrayResource(fileName, audioBytes), fileHeaders));

        try {
            return restClient.post()
                    .uri(properties.getSpeech2signAudioPath())
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(body)
                    .retrieve()
                    .onStatus(HttpStatusCode::is4xxClientError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI speech2sign client error. status={}, fileName={}",
                                clientResponse.getStatusCode().value(),
                                fileName);
                        throw toClientException(clientResponse.getStatusCode());
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI speech2sign server error. status={}, fileName={}",
                                clientResponse.getStatusCode().value(),
                                fileName);
                        throw new TranslationClientException(TranslationClientErrorCode.FASTAPI_SERVER_ERROR);
                    })
                    .body(Speech2SignResponse.class);
        } catch (ResourceAccessException exception) {
            log.error("FastAPI speech2sign connection failed. message={}, fileName={}, contentType={}",
                    exception.getMessage(),
                    fileName,
                    contentType,
                    exception);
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
                        log.error("FastAPI audio asset client error. status={}, fileName={}",
                                clientResponse.getStatusCode().value(),
                                fileName);
                        throw toClientException(clientResponse.getStatusCode());
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (clientRequest, clientResponse) -> {
                        log.error("FastAPI audio asset server error. status={}, fileName={}",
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
            log.error("FastAPI audio asset connection failed. message={}, fileName={}",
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

    private static final class NamedByteArrayResource extends InputStreamResource {

        private final String fileName;
        private final byte[] audioBytes;

        private NamedByteArrayResource(String fileName, byte[] audioBytes) {
            super(new ByteArrayInputStream(audioBytes));
            this.fileName = fileName;
            this.audioBytes = audioBytes;
        }

        @Override
        public String getFilename() {
            return fileName;
        }

        @Override
        public long contentLength() {
            return audioBytes.length;
        }
    }
}
