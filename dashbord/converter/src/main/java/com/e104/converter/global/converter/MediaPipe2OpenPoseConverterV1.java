package com.e104.converter.global.converter;

import com.e104.converter.domain.inference.dto.LandmarkDTO;
import com.e104.converter.domain.inference.dto.MediaPipeRequestDTO;
import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import com.e104.converter.global.constants.KeypointMappingConstants;
import com.e104.converter.global.constants.KeypointMappingConstants.PoseMapping;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class MediaPipe2OpenPoseConverterV1 {

    /**
     * MediaPipe Holistic 결과를 OpenPose 1.3 포맷으로 변환한다.
     *
     * @param request MediaPipe landmarks + 영상 해상도
     * @return OpenPose JSON 포맷 DTO
     */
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

    // ──────────────────────────── Pose 2D ────────────────────────────

    /**
     * Pose: 33개 → 25개, [x, y, c] × 25 = 75값
     * 좌우 반전 적용, Neck/MidHip 중간점 계산
     */
    private List<Double> convertPose(List<LandmarkDTO> landmarks, int W, int H) {
        List<Double> result = new ArrayList<>(75);

        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(75);
        }

        for (PoseMapping mapping : KeypointMappingConstants.POSE_MAP) {
            if (mapping.isCalc) {
                LandmarkDTO a = landmarks.get(mapping.calcA);
                LandmarkDTO b = landmarks.get(mapping.calcB);
                double x = pixelX((a.getX() + b.getX()) / 2.0, W);
                double y = ((a.getY() + b.getY()) / 2.0) * H;
                double c = (a.getVisibility() + b.getVisibility()) / 2.0;
                result.add(x);
                result.add(y);
                result.add(c);
            } else {
                LandmarkDTO lm = landmarks.get(mapping.mpIndex);
                result.add(pixelX(lm.getX(), W));
                result.add(lm.getY() * H);
                result.add(lm.getVisibility());
            }
        }
        return result;
    }

    // ──────────────────────────── Pose 3D ────────────────────────────

    /**
     * Pose 3D: [x, y, z, c] × 25 = 100값
     * 단일 카메라 환경이므로 z는 MediaPipe z값 근사치 사용
     */
    private List<Double> convertPose3d(List<LandmarkDTO> landmarks, int W, int H) {
        List<Double> result = new ArrayList<>(100);

        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(100);
        }

        for (PoseMapping mapping : KeypointMappingConstants.POSE_MAP) {
            if (mapping.isCalc) {
                LandmarkDTO a = landmarks.get(mapping.calcA);
                LandmarkDTO b = landmarks.get(mapping.calcB);
                double x = pixelX((a.getX() + b.getX()) / 2.0, W);
                double y = ((a.getY() + b.getY()) / 2.0) * H;
                double z = (a.getZ() + b.getZ()) / 2.0;
                double c = (a.getVisibility() + b.getVisibility()) / 2.0;
                result.add(x);
                result.add(y);
                result.add(z);
                result.add(c);
            } else {
                LandmarkDTO lm = landmarks.get(mapping.mpIndex);
                result.add(pixelX(lm.getX(), W));
                result.add(lm.getY() * H);
                result.add(lm.getZ());
                result.add(lm.getVisibility());
            }
        }
        return result;
    }

    // ──────────────────────────── Hand 2D ────────────────────────────

    /**
     * Hand: 21개 동일, 단위 변환만, [x, y, c] × 21 = 63값
     * confidence: 검출 시 1.0, 미검출 시 0
     */
    private List<Double> convertHand(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(63);
        }

        List<Double> result = new ArrayList<>(63);
        for (LandmarkDTO lm : landmarks) {
            result.add(pixelX(lm.getX(), W));
            result.add(lm.getY() * H);
            result.add(1.0);
        }
        return result;
    }

    // ──────────────────────────── Hand 3D ────────────────────────────

    /**
     * Hand 3D: [x, y, z, c] × 21 = 84값
     */
    private List<Double> convertHand3d(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(84);
        }

        List<Double> result = new ArrayList<>(84);
        for (LandmarkDTO lm : landmarks) {
            result.add(pixelX(lm.getX(), W));
            result.add(lm.getY() * H);
            result.add(lm.getZ());
            result.add(1.0);
        }
        return result;
    }

    // ──────────────────────────── Face 2D ────────────────────────────

    /**
     * Face: 478개 중 70개 인덱스 선별, [x, y, c] × 70 = 210값
     * confidence: 검출 시 1.0
     */
    private List<Double> convertFace(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(210);
        }

        List<Double> result = new ArrayList<>(210);
        for (int idx : KeypointMappingConstants.FACE_70) {
            if (idx < landmarks.size()) {
                LandmarkDTO lm = landmarks.get(idx);
                result.add(pixelX(lm.getX(), W));
                result.add(lm.getY() * H);
                result.add(1.0);
            } else {
                result.add(0.0);
                result.add(0.0);
                result.add(0.0);
            }
        }
        return result;
    }

    // ──────────────────────────── Face 3D ────────────────────────────

    /**
     * Face 3D: [x, y, z, c] × 70 = 280값
     */
    private List<Double> convertFace3d(List<LandmarkDTO> landmarks, int W, int H) {
        if (landmarks == null || landmarks.isEmpty()) {
            return zeros(280);
        }

        List<Double> result = new ArrayList<>(280);
        for (int idx : KeypointMappingConstants.FACE_70) {
            if (idx < landmarks.size()) {
                LandmarkDTO lm = landmarks.get(idx);
                result.add(pixelX(lm.getX(), W));
                result.add(lm.getY() * H);
                result.add(lm.getZ());
                result.add(1.0);
            } else {
                result.add(0.0);
                result.add(0.0);
                result.add(0.0);
                result.add(0.0);
            }
        }
        return result;
    }

    // ──────────────────────────── 유틸 ────────────────────────────

    /**
     * MediaPipe normalized x coordinate to OpenPose pixel coordinate.
     * NIA label data uses the same left/right pixel orientation, so no mirroring is applied.
     */
    private double pixelX(double normalizedX, int W) {
        return normalizedX * W;
    }

    /** size 크기의 0.0으로 채워진 리스트 반환 (미검출 시) */
    private List<Double> zeros(int size) {
        List<Double> list = new ArrayList<>(size);
        for (int i = 0; i < size; i++) {
            list.add(0.0);
        }
        return list;
    }
}
