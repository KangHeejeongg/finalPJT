package com.ssafy.backend.domain.translation.controller.response;

import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class TranslationResponse {

    private final String text;
    private final String audioBase64;
    private final Double confidence;
    private final Long processingTimeMs;
    private final String audioMimeType;

    public static TranslationResponse from(Sign2SpeechServiceResponse response) {
        return TranslationResponse.builder()
                .text(response.getText())
                .audioBase64(response.getAudioBase64())
                .confidence(response.getConfidence())
                .processingTimeMs(response.getProcessingTimeMs())
                .audioMimeType(response.getAudioMimeType())
                .build();
    }
}
