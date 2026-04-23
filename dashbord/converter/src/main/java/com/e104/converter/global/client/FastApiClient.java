package com.e104.converter.global.client;

import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import com.e104.converter.global.exception.FastApiBadRequestException;
import com.e104.converter.global.exception.FastApiConnectionException;
import com.e104.converter.global.exception.FastApiNotFoundException;
import com.e104.converter.global.exception.FastApiServerException;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatusCode;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.HttpServerErrorException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestTemplate;

import java.util.List;

@Slf4j
@Component
@RequiredArgsConstructor
public class FastApiClient {

    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper;

    @Value("${fastapi.url}")
    private String fastApiUrl;

    /** 단일 프레임 추론 */
    public Object inference(OpenPoseResponseDTO openPoseData) {
        return post(fastApiUrl + "/inference", toJsonBody(openPoseData));
    }

    /** 전체 녹화 시퀀스 추론 (수어 분류용) */
    public Object inferenceAll(List<OpenPoseResponseDTO> frames) {
        return post(fastApiUrl + "/inference/record", toJsonBody(frames));
    }

    private Object toJsonBody(Object body) {
        return objectMapper.convertValue(body, Object.class);
    }

    private Object post(String url, Object body) {
        try {
            return restTemplate.postForObject(url, body, Object.class);
        } catch (HttpClientErrorException e) {
            throw toClientException(e);
        } catch (HttpServerErrorException e) {
            log.error("FastAPI 서버 오류: status={} body={}", e.getStatusCode(), e.getResponseBodyAsString());
            throw new FastApiServerException(e.getStatusCode().value(), "FastAPI 서버 오류가 발생했습니다 (status=" + e.getStatusCode().value() + ")");
        } catch (ResourceAccessException e) {
            log.error("FastAPI 연결 실패: {}", e.getMessage());
            throw new FastApiConnectionException("FastAPI 서버에 연결할 수 없습니다: " + e.getMessage());
        }
    }

    private RuntimeException toClientException(HttpClientErrorException e) {
        HttpStatusCode status = e.getStatusCode();
        String body = e.getResponseBodyAsString();
        log.error("FastAPI 클라이언트 오류: status={} body={}", status, body);

        if (status.value() == 400) return new FastApiBadRequestException("잘못된 요청입니다: " + body);
        if (status.value() == 404) return new FastApiNotFoundException("FastAPI 엔드포인트를 찾을 수 없습니다: " + body);

        // 그 외 4xx — 공통 서버 오류로 감싸서 반환
        throw new FastApiServerException(status.value(), "FastAPI 요청 오류 (status=" + status.value() + "): " + body);
    }
}
