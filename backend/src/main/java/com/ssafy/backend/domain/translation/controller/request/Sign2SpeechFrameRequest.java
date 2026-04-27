package com.ssafy.backend.domain.translation.controller.request;

import com.ssafy.backend.domain.translation.service.request.Sign2SpeechFrameServiceRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Min;
import java.util.Collections;
import java.util.List;
import lombok.Getter;
import lombok.NoArgsConstructor;

@Getter
@NoArgsConstructor
public class Sign2SpeechFrameRequest {

    @Min(0)
    private int frameIndex;

    @Valid
    private List<LandmarkRequest> poseLandmarks;

    @Valid
    private List<LandmarkRequest> leftHandLandmarks;

    @Valid
    private List<LandmarkRequest> rightHandLandmarks;

    @Valid
    private List<LandmarkRequest> faceLandmarks;

    public Sign2SpeechFrameServiceRequest toServiceRequest() {
        return Sign2SpeechFrameServiceRequest.builder()
                .frameIndex(frameIndex)
                .poseLandmarks(toLandmarkServiceRequests(poseLandmarks))
                .leftHandLandmarks(toLandmarkServiceRequests(leftHandLandmarks))
                .rightHandLandmarks(toLandmarkServiceRequests(rightHandLandmarks))
                .faceLandmarks(toLandmarkServiceRequests(faceLandmarks))
                .build();
    }

    private List<com.ssafy.backend.domain.translation.service.request.LandmarkServiceRequest> toLandmarkServiceRequests(
            List<LandmarkRequest> landmarkRequests
    ) {
        if (landmarkRequests == null) {
            return Collections.emptyList();
        }

        return landmarkRequests.stream()
                .map(LandmarkRequest::toServiceRequest)
                .toList();
    }
}
