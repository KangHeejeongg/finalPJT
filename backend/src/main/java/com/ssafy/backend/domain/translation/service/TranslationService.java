package com.ssafy.backend.domain.translation.service;

import com.ssafy.backend.domain.translation.service.request.Sign2SpeechServiceRequest;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechAudioServiceResponse;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import com.ssafy.backend.global.client.translation.TranslationClient;
import com.ssafy.backend.global.client.translation.response.Sign2SpeechAudioResponse;
import com.ssafy.backend.global.client.translation.response.Sign2SpeechResponse;
import java.net.URI;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
@Slf4j
public class TranslationService {

    private static final String SPRING_AUDIO_PROXY_BASE_PATH = "/api/assets/audio";

    private final TranslationClient translationClient;

    public Sign2SpeechServiceResponse sign2speech(Sign2SpeechServiceRequest request) {
        int frameCount = request.getFrames() != null ? request.getFrames().size() : 0;
        long startAt = System.currentTimeMillis();
        log.info("sign-to-speech service 요청 시작 - type={}, frameCount={}", request.getType(), frameCount);

        Sign2SpeechResponse response = translationClient.sign2speech(request.toClientRequest());
        Sign2SpeechServiceResponse serviceResponse = Sign2SpeechServiceResponse.builder()
                .type(response.getType())
                .source(response.getSource())
                .glosses(response.getGlosses())
                .korean(response.getKorean())
                .audioUrl(toSpringAudioUrl(response.getAudioUrl()))
                .audio(toAudioResponse(response.getAudio()))
                .build();

        long elapsedMs = System.currentTimeMillis() - startAt;
        int glossCount = serviceResponse.getGlosses() != null ? serviceResponse.getGlosses().size() : 0;
        boolean hasAudio = serviceResponse.getAudioUrl() != null && !serviceResponse.getAudioUrl().isBlank();
        log.info("sign-to-speech service 응답 종료 - type={}, glossCount={}, hasAudio={}, elapsedMs={}",
                serviceResponse.getType(),
                glossCount,
                hasAudio,
                elapsedMs);

        return serviceResponse;
    }

    private Sign2SpeechAudioServiceResponse toAudioResponse( Sign2SpeechAudioResponse response) {
        if (response == null) {
            return null;
        }

        return Sign2SpeechAudioServiceResponse.builder()
                .format(response.getFormat())
                .contentType(response.getContentType())
                .url(toSpringAudioUrl(response.getUrl()))
                .build();
    }

    private String toSpringAudioUrl(String audioUrl) {
        // FastAPI가 준 오디오 경로에서 파일명만 추출해서 Spring 프록시 경로로 다시 만든다.
        // 예: "/static/audio/abc.mp3" -> "/api/assets/audio/abc.mp3"
        // 예: "https://runpod.example.com/static/audio/abc.mp3" -> "/api/assets/audio/abc.mp3"
        if (audioUrl == null || audioUrl.isBlank()) {
            return audioUrl;
        }

        String path = extractPath(audioUrl);
        String fileName = path.substring(path.lastIndexOf('/') + 1);
        return SPRING_AUDIO_PROXY_BASE_PATH + "/" + fileName;
    }

    private String extractPath(String urlOrPath) {
        // 절대 URL이 들어오면 호스트/스킴을 제거하고 path만 남긴다.
        // 예: "https://runpod.example.com/static/audio/abc.mp3" -> "/static/audio/abc.mp3"
        // 이미 상대 경로가 들어오면 그대로 반환한다.
        // 예: "/static/audio/abc.mp3" -> "/static/audio/abc.mp3"
        if (urlOrPath.startsWith("http://") || urlOrPath.startsWith("https://")) {
            return URI.create(urlOrPath).getPath();
        }
        return urlOrPath;
    }
}
