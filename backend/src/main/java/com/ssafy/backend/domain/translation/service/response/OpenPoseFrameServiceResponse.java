package com.ssafy.backend.domain.translation.service.response;

import java.util.List;
import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class OpenPoseFrameServiceResponse {

    private final double version;
    private final List<OpenPosePerson> people;

    @Getter
    @Builder
    public static class OpenPosePerson {

        private final List<Double> poseKeypoints2d;
        private final List<Double> handLeftKeypoints2d;
        private final List<Double> handRightKeypoints2d;
        private final List<Double> faceKeypoints2d;
        private final List<Double> poseKeypoints3d;
        private final List<Double> faceKeypoints3d;
        private final List<Double> handLeftKeypoints3d;
        private final List<Double> handRightKeypoints3d;
    }
}
