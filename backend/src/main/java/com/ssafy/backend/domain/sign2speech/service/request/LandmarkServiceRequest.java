package com.ssafy.backend.domain.sign2speech.service.request;

import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class LandmarkServiceRequest {

    private final double x;
    private final double y;
    private final double z;
    private final Double visibility;
}
