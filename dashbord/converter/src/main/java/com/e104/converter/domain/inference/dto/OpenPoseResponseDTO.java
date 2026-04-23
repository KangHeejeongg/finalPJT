package com.e104.converter.domain.inference.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class OpenPoseResponseDTO {

    private double version;
    private List<OpenPosePerson> people;

    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    public static class OpenPosePerson {

        @JsonProperty("person_id")
        private int personId;

        @JsonProperty("pose_keypoints_2d")
        private List<Double> poseKeypoints2d;

        @JsonProperty("face_keypoints_2d")
        private List<Double> faceKeypoints2d;

        @JsonProperty("hand_left_keypoints_2d")
        private List<Double> handLeftKeypoints2d;

        @JsonProperty("hand_right_keypoints_2d")
        private List<Double> handRightKeypoints2d;

        @JsonProperty("pose_keypoints_3d")
        private List<Double> poseKeypoints3d;

        @JsonProperty("face_keypoints_3d")
        private List<Double> faceKeypoints3d;

        @JsonProperty("hand_left_keypoints_3d")
        private List<Double> handLeftKeypoints3d;

        @JsonProperty("hand_right_keypoints_3d")
        private List<Double> handRightKeypoints3d;
    }
}
