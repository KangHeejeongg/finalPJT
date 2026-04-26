package com.ssafy.backend.domain.translation.service.response;

import com.ssafy.backend.domain.translation.client.fastapi.response.Sign2SpeechResponse;
import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class Sign2SpeechServiceResponse {

    private final String text;
    private final String audioBase64;
    private final Double confidence;
    private final Long processingTimeMs;
    private final String audioMimeType;

    public static Sign2SpeechServiceResponse from(Sign2SpeechResponse response) {
        return Sign2SpeechServiceResponse.builder()
                .text(response.getText())
                .audioBase64(response.getAudioBase64())
                .confidence(response.getConfidence())
                .processingTimeMs(response.getProcessingTimeMs())
                .audioMimeType(response.getAudioMimeType())
                .build();
    }
}
