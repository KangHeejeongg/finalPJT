package com.ssafy.backend.domain.translation.controller;

import com.ssafy.backend.domain.translation.controller.request.Sign2SpeechRequest;
import com.ssafy.backend.domain.translation.controller.response.Sign2SpeechResponse;
import com.ssafy.backend.domain.translation.service.TranslationService;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import com.ssafy.backend.global.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/translation")
@RequiredArgsConstructor
@Slf4j
public class TranslationController {

    private final TranslationService translationService;

    @PostMapping("/sign-to-speech")
    public ResponseEntity<ApiResponse<Sign2SpeechResponse>> sign2speech(
            @RequestBody @Valid Sign2SpeechRequest request
    ) {
        int frameCount = request.getFrames() != null ? request.getFrames().size() : 0;
        long startAt = System.currentTimeMillis();

        log.info("sign-to-speech 요청 수신 - type={}, frameCount={}", request.getType(), frameCount);

        Sign2SpeechServiceResponse serviceResponse = translationService.sign2speech(request.toServiceRequest());

        long elapsedMs = System.currentTimeMillis() - startAt;
        int glossCount = serviceResponse.getGlosses() != null ? serviceResponse.getGlosses().size() : 0;
        boolean hasAudio = serviceResponse.getAudioUrl() != null && !serviceResponse.getAudioUrl().isBlank();

        log.info("sign-to-speech 응답 반환 - type={}, glossCount={}, hasAudio={}, elapsedMs={}",
                serviceResponse.getType(),
                glossCount,
                hasAudio,
                elapsedMs);

        return ResponseEntity.ok(ApiResponse.success(Sign2SpeechResponse.from(serviceResponse)));
    }
}
