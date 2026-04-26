package com.ssafy.backend.domain.translation.client.fastapi.response;

import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;

@Getter
@NoArgsConstructor
public class Sign2SpeechResponse {

    private String text;
    private String audioBase64;
    private Double confidence;
    private Long processingTimeMs;
    private String audioMimeType;

    @Builder
    public Sign2SpeechResponse(
            String text,
            String audioBase64,
            Double confidence,
            Long processingTimeMs,
            String audioMimeType
    ) {
        this.text = text;
        this.audioBase64 = audioBase64;
        this.confidence = confidence;
        this.processingTimeMs = processingTimeMs;
        this.audioMimeType = audioMimeType;
    }
}
