package com.ssafy.backend.domain.translation.converter;

import com.ssafy.backend.domain.translation.converter.mapper.FaceMappingTable;
import com.ssafy.backend.domain.translation.converter.mapper.PoseMappingTable;
import com.ssafy.backend.domain.translation.service.request.LandmarkServiceRequest;
import com.ssafy.backend.domain.translation.service.request.Sign2SpeechFrameServiceRequest;
import com.ssafy.backend.domain.translation.service.request.Sign2SpeechServiceRequest;
import com.ssafy.backend.domain.translation.service.response.OpenPoseFrameServiceResponse;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import org.springframework.stereotype.Component;

@Component
public class MediaPipeToOpenPoseConverterV1 implements MediaPipeToOpenPoseConverter {

    private static final double OPEN_POSE_VERSION = 1.2;
    private static final int HAND_POINT_COUNT = 21;
    private static final double MIN_CONFIDENCE = 0.1;
    private static final double DETECTED_CONFIDENCE = 1.0;

    @Override
    public List<OpenPoseFrameServiceResponse> convert(Sign2SpeechServiceRequest request) {
        List<Sign2SpeechFrameServiceRequest> frames = request.getFrames();
        if (frames == null || frames.isEmpty()) {
            return Collections.emptyList();
        }

        return frames.stream()
                .map(frame -> convertFrame(frame, request.getFrameWidth(), request.getFrameHeight(), request.isMirrored()))
                .toList();
    }

    public OpenPoseFrameServiceResponse convertFrame(
            Sign2SpeechFrameServiceRequest frame,
            int frameWidth,
            int frameHeight,
            boolean isMirrored
    ) {
        OpenPoseFrameServiceResponse.OpenPosePerson person = OpenPoseFrameServiceResponse.OpenPosePerson.builder()
                .poseKeypoints2d(convertPose(frame.getPoseLandmarks(), frameWidth, frameHeight, isMirrored))
                .handLeftKeypoints2d(convertHand(frame.getLeftHandLandmarks(), frameWidth, frameHeight, isMirrored))
                .handRightKeypoints2d(convertHand(frame.getRightHandLandmarks(), frameWidth, frameHeight, isMirrored))
                .faceKeypoints2d(convertFace(frame.getFaceLandmarks(), frameWidth, frameHeight, isMirrored))
                .poseKeypoints3d(Collections.emptyList())
                .faceKeypoints3d(Collections.emptyList())
                .handLeftKeypoints3d(Collections.emptyList())
                .handRightKeypoints3d(Collections.emptyList())
                .build();

        return OpenPoseFrameServiceResponse.builder()
                .version(OPEN_POSE_VERSION)
                .people(List.of(person))
                .build();
    }

    private List<Double> convertPose(List<LandmarkServiceRequest> landmarks, int frameWidth, int frameHeight, boolean isMirrored) {
        List<Double> result = new ArrayList<>(PoseMappingTable.POSE_POINT_COUNT * 3);

        addPosePoint(result, landmarks, PoseMappingTable.NOSE, frameWidth, frameHeight, isMirrored);
        addMidpoint(result, landmarks, PoseMappingTable.LEFT_SHOULDER, PoseMappingTable.RIGHT_SHOULDER, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_SHOULDER, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_ELBOW, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_WRIST, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_SHOULDER, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_ELBOW, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_WRIST, frameWidth, frameHeight, isMirrored);
        addMidpoint(result, landmarks, PoseMappingTable.LEFT_HIP, PoseMappingTable.RIGHT_HIP, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_HIP, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_KNEE, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_ANKLE, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_HIP, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_KNEE, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_ANKLE, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_EYE, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_EYE, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_EAR, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_EAR, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_FOOT_INDEX, frameWidth, frameHeight, isMirrored);
        addZeros(result, 3);
        addPosePoint(result, landmarks, PoseMappingTable.LEFT_HEEL, frameWidth, frameHeight, isMirrored);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_FOOT_INDEX, frameWidth, frameHeight, isMirrored);
        addZeros(result, 3);
        addPosePoint(result, landmarks, PoseMappingTable.RIGHT_HEEL, frameWidth, frameHeight, isMirrored);

        return result;
    }

    private List<Double> convertHand(List<LandmarkServiceRequest> landmarks, int frameWidth, int frameHeight, boolean isMirrored) {
        List<Double> result = new ArrayList<>(HAND_POINT_COUNT * 3);

        for (int i = 0; i < HAND_POINT_COUNT; i++) {
            LandmarkServiceRequest landmark = getLandmark(landmarks, i);
            addPoint(result, landmark, frameWidth, frameHeight, isMirrored, DETECTED_CONFIDENCE);
        }

        return result;
    }

    private List<Double> convertFace(List<LandmarkServiceRequest> landmarks, int frameWidth, int frameHeight, boolean isMirrored) {
        List<Double> result = new ArrayList<>(FaceMappingTable.OPEN_POSE_FACE_70.length * 3);

        for (int index : FaceMappingTable.OPEN_POSE_FACE_70) {
            LandmarkServiceRequest landmark = getLandmark(landmarks, index);
            addPoint(result, landmark, frameWidth, frameHeight, isMirrored, DETECTED_CONFIDENCE);
        }

        return result;
    }

    private void addPosePoint(
            List<Double> result,
            List<LandmarkServiceRequest> landmarks,
            int index,
            int frameWidth,
            int frameHeight,
            boolean isMirrored
    ) {
        LandmarkServiceRequest landmark = getLandmark(landmarks, index);
        double confidence = landmark != null && landmark.getVisibility() != null ? landmark.getVisibility() : 0.0;
        addPoint(result, landmark, frameWidth, frameHeight, isMirrored, confidence);
    }

    private void addMidpoint(
            List<Double> result,
            List<LandmarkServiceRequest> landmarks,
            int leftIndex,
            int rightIndex,
            int frameWidth,
            int frameHeight,
            boolean isMirrored
    ) {
        LandmarkServiceRequest left = getLandmark(landmarks, leftIndex);
        LandmarkServiceRequest right = getLandmark(landmarks, rightIndex);

        if (left == null || right == null || left.getVisibility() == null || right.getVisibility() == null) {
            addZeros(result, 3);
            return;
        }

        double midpointX = (left.getX() + right.getX()) / 2.0;
        double midpointY = (left.getY() + right.getY()) / 2.0;
        double confidence = Math.min(left.getVisibility(), right.getVisibility());

        addPoint(
                result,
                LandmarkServiceRequest.builder()
                        .x(midpointX)
                        .y(midpointY)
                        .z((left.getZ() + right.getZ()) / 2.0)
                        .visibility(confidence)
                        .build(),
                frameWidth,
                frameHeight,
                isMirrored,
                confidence
        );
    }

    private void addPoint(
            List<Double> result,
            LandmarkServiceRequest landmark,
            int frameWidth,
            int frameHeight,
            boolean isMirrored,
            double confidence
    ) {
        if (landmark == null || confidence < MIN_CONFIDENCE) {
            addZeros(result, 3);
            return;
        }

        double normalizedX = clamp(landmark.getX());
        double normalizedY = clamp(landmark.getY());
        double convertedX = isMirrored ? 1.0 - normalizedX : normalizedX;

        result.add(convertedX * frameWidth);
        result.add(normalizedY * frameHeight);
        result.add(confidence);
    }

    private LandmarkServiceRequest getLandmark(List<LandmarkServiceRequest> landmarks, int index) {
        if (landmarks == null || index < 0 || index >= landmarks.size()) {
            return null;
        }
        return landmarks.get(index);
    }

    private double clamp(double value) {
        return Math.min(Math.max(value, 0.0), 1.0);
    }

    private void addZeros(List<Double> result, int count) {
        for (int i = 0; i < count; i++) {
            result.add(0.0);
        }
    }
}
