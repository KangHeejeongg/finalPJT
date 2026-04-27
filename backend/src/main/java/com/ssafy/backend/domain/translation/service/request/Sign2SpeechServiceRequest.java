package com.ssafy.backend.domain.translation.service.request;

import java.util.List;
import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class Sign2SpeechServiceRequest {

    private final int fps;
    private final int frameWidth;
    private final int frameHeight;
    private final boolean isMirrored;
    private final List<Sign2SpeechFrameServiceRequest> frames;
}
