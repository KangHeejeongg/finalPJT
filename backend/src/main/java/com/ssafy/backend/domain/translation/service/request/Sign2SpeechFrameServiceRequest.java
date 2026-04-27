package com.ssafy.backend.domain.translation.service.request;

import java.util.List;
import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class Sign2SpeechFrameServiceRequest {

    private final int frameIndex;
    private final List<LandmarkServiceRequest> poseLandmarks;
    private final List<LandmarkServiceRequest> leftHandLandmarks;
    private final List<LandmarkServiceRequest> rightHandLandmarks;
    private final List<LandmarkServiceRequest> faceLandmarks;
}
