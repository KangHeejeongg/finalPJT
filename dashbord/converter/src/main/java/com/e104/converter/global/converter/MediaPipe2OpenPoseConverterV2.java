package com.e104.converter.global.converter;

import com.e104.converter.domain.inference.dto.LandmarkDTO;
import com.e104.converter.domain.inference.dto.MediaPipeRequestDTO;
import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import com.e104.converter.global.constants.KeypointMappingConstants;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

@Component("mediaPipe2OpenPoseConverterV2")
public class MediaPipe2OpenPoseConverterV2 {

    private static final int POSE_POINT_COUNT = 25;
    private static final int HAND_POINT_COUNT = 21;
    private static final int FACE_POINT_COUNT = 70;
    private static final double HAND_FACE_CONFIDENCE = 1.0;

    public OpenPoseResponseDTO convert(MediaPipeRequestDTO request) {
        int W = request.getVideoWidth();
        int H = request.getVideoHeight();

        List<Double> pose2d = convertPose(request.getPoseLandmarks(), W, H);
        List<Double> pose3d = convertPose3d(request.getPoseLandmarks(), W, H);
        List<Double> face2d = convertFace(request.getFaceLandmarks(), W, H);
        List<Double> face3d = convertFace3d(request.getFaceLandmarks(), W, H);
        List<Double> handLeft2d = convertHand(request.getLeftHandLandmarks(), W, H);
        List<Double> handLeft3d = convertHand3d(request.getLeftHandLandmarks(), W, H);
        List<Double> handRight2d = convertHand(request.getRightHandLandmarks(), W, H);
        List<Double> handRight3d = convertHand3d(request.getRightHandLandmarks(), W, H);

        OpenPoseResponseDTO.OpenPosePerson person = OpenPoseResponseDTO.OpenPosePerson.builder()
                .personId(-1)
                .poseKeypoints2d(pose2d)
                .faceKeypoints2d(face2d)
                .handLeftKeypoints2d(handLeft2d)
                .handRightKeypoints2d(handRight2d)
                .poseKeypoints3d(pose3d)
                .faceKeypoints3d(face3d)
                .handLeftKeypoints3d(handLeft3d)
                .handRightKeypoints3d(handRight3d)
                .build();

        return OpenPoseResponseDTO.builder()
                .version(1.3)
                .people(Collections.singletonList(person))
                .build();
    }

    private List<Double> convertPose(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(POSE_POINT_COUNT * 3);
        }

        List<Double> result = new ArrayList<>(POSE_POINT_COUNT * 3);

        addPoint2d(result, landmarks, 0, W, H);              // 0 Nose
        addMidpoint2d(result, landmarks, 11, 12, W, H);      // 1 Neck
        addPoint2d(result, landmarks, 12, W, H);             // 2 RShoulder
        addPoint2d(result, landmarks, 14, W, H);             // 3 RElbow
        addPoint2d(result, landmarks, 16, W, H);             // 4 RWrist
        addPoint2d(result, landmarks, 11, W, H);             // 5 LShoulder
        addPoint2d(result, landmarks, 13, W, H);             // 6 LElbow
        addPoint2d(result, landmarks, 15, W, H);             // 7 LWrist
        addMidpoint2d(result, landmarks, 23, 24, W, H);      // 8 MidHip
        addPoint2d(result, landmarks, 24, W, H);             // 9 RHip
        addPoint2d(result, landmarks, 26, W, H);             // 10 RKnee
        addPoint2d(result, landmarks, 28, W, H);             // 11 RAnkle
        addPoint2d(result, landmarks, 23, W, H);             // 12 LHip
        addPoint2d(result, landmarks, 25, W, H);             // 13 LKnee
        addPoint2d(result, landmarks, 27, W, H);             // 14 LAnkle
        addPoint2d(result, landmarks, 5, W, H);              // 15 REye
        addPoint2d(result, landmarks, 2, W, H);              // 16 LEye
        addPoint2d(result, landmarks, 8, W, H);              // 17 REar
        addPoint2d(result, landmarks, 7, W, H);              // 18 LEar
        addPoint2d(result, landmarks, 31, W, H);             // 19 LBigToe
        addPoint2d(result, landmarks, 31, W, H);             // 20 LSmallToe fallback
        addPoint2d(result, landmarks, 29, W, H);             // 21 LHeel
        addPoint2d(result, landmarks, 32, W, H);             // 22 RBigToe
        addPoint2d(result, landmarks, 32, W, H);             // 23 RSmallToe fallback
        addPoint2d(result, landmarks, 30, W, H);             // 24 RHeel

        return result;
    }

    private List<Double> convertPose3d(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(POSE_POINT_COUNT * 4);
        }

        List<Double> result = new ArrayList<>(POSE_POINT_COUNT * 4);

        addPoint3d(result, landmarks, 0, W, H);
        addMidpoint3d(result, landmarks, 11, 12, W, H);
        addPoint3d(result, landmarks, 12, W, H);
        addPoint3d(result, landmarks, 14, W, H);
        addPoint3d(result, landmarks, 16, W, H);
        addPoint3d(result, landmarks, 11, W, H);
        addPoint3d(result, landmarks, 13, W, H);
        addPoint3d(result, landmarks, 15, W, H);
        addMidpoint3d(result, landmarks, 23, 24, W, H);
        addPoint3d(result, landmarks, 24, W, H);
        addPoint3d(result, landmarks, 26, W, H);
        addPoint3d(result, landmarks, 28, W, H);
        addPoint3d(result, landmarks, 23, W, H);
        addPoint3d(result, landmarks, 25, W, H);
        addPoint3d(result, landmarks, 27, W, H);
        addPoint3d(result, landmarks, 5, W, H);
        addPoint3d(result, landmarks, 2, W, H);
        addPoint3d(result, landmarks, 8, W, H);
        addPoint3d(result, landmarks, 7, W, H);
        addPoint3d(result, landmarks, 31, W, H);
        addPoint3d(result, landmarks, 31, W, H);
        addPoint3d(result, landmarks, 29, W, H);
        addPoint3d(result, landmarks, 32, W, H);
        addPoint3d(result, landmarks, 32, W, H);
        addPoint3d(result, landmarks, 30, W, H);

        return result;
    }

    private List<Double> convertHand(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(HAND_POINT_COUNT * 3);
        }

        List<Double> result = new ArrayList<>(HAND_POINT_COUNT * 3);
        for (int i = 0; i < HAND_POINT_COUNT; i++) {
            if (i < landmarks.size()) {
                LandmarkDTO lm = landmarks.get(i);
                result.add(pixelX(lm.getX(), W));
                result.add(pixelY(lm.getY(), H));
                result.add(HAND_FACE_CONFIDENCE);
            } else {
                addZeros(result, 3);
            }
        }
        return result;
    }

    private List<Double> convertHand3d(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(HAND_POINT_COUNT * 4);
        }

        List<Double> result = new ArrayList<>(HAND_POINT_COUNT * 4);
        for (int i = 0; i < HAND_POINT_COUNT; i++) {
            if (i < landmarks.size()) {
                LandmarkDTO lm = landmarks.get(i);
                result.add(pixelX(lm.getX(), W));
                result.add(pixelY(lm.getY(), H));
                result.add(lm.getZ());
                result.add(HAND_FACE_CONFIDENCE);
            } else {
                addZeros(result, 4);
            }
        }
        return result;
    }

    private List<Double> convertFace(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(FACE_POINT_COUNT * 3);
        }

        List<Double> result = new ArrayList<>(FACE_POINT_COUNT * 3);
        for (int idx : KeypointMappingConstants.FACE_70) {
            if (idx < landmarks.size()) {
                LandmarkDTO lm = landmarks.get(idx);
                result.add(pixelX(lm.getX(), W));
                result.add(pixelY(lm.getY(), H));
                result.add(HAND_FACE_CONFIDENCE);
            } else {
                addZeros(result, 3);
            }
        }
        return result;
    }

    private List<Double> convertFace3d(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(FACE_POINT_COUNT * 4);
        }

        List<Double> result = new ArrayList<>(FACE_POINT_COUNT * 4);
        for (int idx : KeypointMappingConstants.FACE_70) {
            if (idx < landmarks.size()) {
                LandmarkDTO lm = landmarks.get(idx);
                result.add(pixelX(lm.getX(), W));
                result.add(pixelY(lm.getY(), H));
                result.add(lm.getZ());
                result.add(HAND_FACE_CONFIDENCE);
            } else {
                addZeros(result, 4);
            }
        }
        return result;
    }

    private void addPoint2d(List<Double> result, List<LandmarkDTO> landmarks, int index, int W, int H) {
        if (index >= landmarks.size()) {
            addZeros(result, 3);
            return;
        }
        LandmarkDTO lm = landmarks.get(index);
        result.add(pixelX(lm.getX(), W));
        result.add(pixelY(lm.getY(), H));
        result.add(lm.getVisibility());
    }

    private void addPoint3d(List<Double> result, List<LandmarkDTO> landmarks, int index, int W, int H) {
        if (index >= landmarks.size()) {
            addZeros(result, 4);
            return;
        }
        LandmarkDTO lm = landmarks.get(index);
        result.add(pixelX(lm.getX(), W));
        result.add(pixelY(lm.getY(), H));
        result.add(lm.getZ());
        result.add(lm.getVisibility());
    }

    private void addMidpoint2d(List<Double> result, List<LandmarkDTO> landmarks, int aIndex, int bIndex, int W, int H) {
        if (aIndex >= landmarks.size() || bIndex >= landmarks.size()) {
            addZeros(result, 3);
            return;
        }
        LandmarkDTO a = landmarks.get(aIndex);
        LandmarkDTO b = landmarks.get(bIndex);
        result.add(pixelX((a.getX() + b.getX()) / 2.0, W));
        result.add(pixelY((a.getY() + b.getY()) / 2.0, H));
        result.add((a.getVisibility() + b.getVisibility()) / 2.0);
    }

    private void addMidpoint3d(List<Double> result, List<LandmarkDTO> landmarks, int aIndex, int bIndex, int W, int H) {
        if (aIndex >= landmarks.size() || bIndex >= landmarks.size()) {
            addZeros(result, 4);
            return;
        }
        LandmarkDTO a = landmarks.get(aIndex);
        LandmarkDTO b = landmarks.get(bIndex);
        result.add(pixelX((a.getX() + b.getX()) / 2.0, W));
        result.add(pixelY((a.getY() + b.getY()) / 2.0, H));
        result.add((a.getZ() + b.getZ()) / 2.0);
        result.add((a.getVisibility() + b.getVisibility()) / 2.0);
    }

    private double pixelX(double normalizedX, int W) {
        return normalizedX * W;
    }

    private double pixelY(double normalizedY, int H) {
        return normalizedY * H;
    }

    private List<Double> zeros(int size) {
        List<Double> list = new ArrayList<>(size);
        for (int i = 0; i < size; i++) {
            list.add(0.0);
        }
        return list;
    }

    private void addZeros(List<Double> result, int count) {
        for (int i = 0; i < count; i++) {
            result.add(0.0);
        }
    }
}
