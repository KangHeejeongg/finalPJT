package com.ssafy.backend.domain.translation.client.fastapi.response;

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
}
