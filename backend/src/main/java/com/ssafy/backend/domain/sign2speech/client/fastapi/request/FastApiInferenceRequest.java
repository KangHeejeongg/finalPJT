package com.ssafy.backend.domain.sign2speech.client.fastapi.request;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.ssafy.backend.domain.sign2speech.service.response.OpenPoseFrameServiceResponse;
import java.util.List;
import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class FastApiInferenceRequest {

    private final int fps;

    private final List<OpenPoseFrame> frames;

    public static FastApiInferenceRequest from(int fps, List<OpenPoseFrameServiceResponse> frames) {
        return FastApiInferenceRequest.builder()
                .fps(fps)
                .frames(frames.stream().map(OpenPoseFrame::from).toList())
                .build();
    }

    @Getter
    @Builder
    public static class OpenPoseFrame {

        private final double version;
        private final List<OpenPosePerson> people;

        public static OpenPoseFrame from(OpenPoseFrameServiceResponse response) {
            return OpenPoseFrame.builder()
                    .version(response.getVersion())
                    .people(response.getPeople().stream().map(OpenPosePerson::from).toList())
                    .build();
        }
    }

    @Getter
    @Builder
    public static class OpenPosePerson {

        @JsonProperty("pose_keypoints_2d")
        private final List<Double> poseKeypoints2d;

        @JsonProperty("hand_left_keypoints_2d")
        private final List<Double> handLeftKeypoints2d;

        @JsonProperty("hand_right_keypoints_2d")
        private final List<Double> handRightKeypoints2d;

        @JsonProperty("face_keypoints_2d")
        private final List<Double> faceKeypoints2d;

        @JsonProperty("pose_keypoints_3d")
        private final List<Double> poseKeypoints3d;

        @JsonProperty("face_keypoints_3d")
        private final List<Double> faceKeypoints3d;

        @JsonProperty("hand_left_keypoints_3d")
        private final List<Double> handLeftKeypoints3d;

        @JsonProperty("hand_right_keypoints_3d")
        private final List<Double> handRightKeypoints3d;

        public static OpenPosePerson from(OpenPoseFrameServiceResponse.OpenPosePerson person) {
            return OpenPosePerson.builder()
                    .poseKeypoints2d(person.getPoseKeypoints2d())
                    .handLeftKeypoints2d(person.getHandLeftKeypoints2d())
                    .handRightKeypoints2d(person.getHandRightKeypoints2d())
                    .faceKeypoints2d(person.getFaceKeypoints2d())
                    .poseKeypoints3d(person.getPoseKeypoints3d())
                    .faceKeypoints3d(person.getFaceKeypoints3d())
                    .handLeftKeypoints3d(person.getHandLeftKeypoints3d())
                    .handRightKeypoints3d(person.getHandRightKeypoints3d())
                    .build();
        }
    }
}
