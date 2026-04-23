package com.e104.converter.global.constants;

public class KeypointMappingConstants {

    private KeypointMappingConstants() {}

    /**
     * MediaPipe(33개) → OpenPose(25개) Pose 인덱스 매핑 테이블
     *
     * mpIndex >= 0  : MediaPipe 직접 인덱스
     * mpIndex == -1 : calcA, calcB 두 점의 중간점 계산
     */
    public static final PoseMapping[] POSE_MAP = {
        PoseMapping.direct(0),        //  0: Nose
        PoseMapping.calc(11, 12),     //  1: Neck       ← (LShoulder + RShoulder) / 2
        PoseMapping.direct(12),       //  2: RShoulder
        PoseMapping.direct(14),       //  3: RElbow
        PoseMapping.direct(16),       //  4: RWrist
        PoseMapping.direct(11),       //  5: LShoulder
        PoseMapping.direct(13),       //  6: LElbow
        PoseMapping.direct(15),       //  7: LWrist
        PoseMapping.calc(23, 24),     //  8: MidHip     ← (LHip + RHip) / 2
        PoseMapping.direct(24),       //  9: RHip
        PoseMapping.direct(26),       // 10: RKnee
        PoseMapping.direct(28),       // 11: RAnkle
        PoseMapping.direct(23),       // 12: LHip
        PoseMapping.direct(25),       // 13: LKnee
        PoseMapping.direct(27),       // 14: LAnkle
        PoseMapping.direct(5),        // 15: REye
        PoseMapping.direct(2),        // 16: LEye
        PoseMapping.direct(8),        // 17: REar
        PoseMapping.direct(7),        // 18: LEar
        PoseMapping.direct(31),       // 19: LBigToe
        PoseMapping.direct(17),       // 20: LSmallToe  ← 근사값
        PoseMapping.direct(29),       // 21: LHeel
        PoseMapping.direct(32),       // 22: RBigToe
        PoseMapping.direct(18),       // 23: RSmallToe  ← 근사값
        PoseMapping.direct(30),       // 24: RHeel
    };

    /**
     * MediaPipe Face 478개 중 OpenPose 70개에 해당하는 인덱스
     */
    public static final int[] FACE_70 = {
        // 윤곽선 17개
        127, 234, 93, 58, 172, 136, 149, 148, 152,
        377, 400, 378, 379, 365, 397, 288, 361,
        // 눈썹 10개 (좌5 + 우5)
        70, 63, 105, 66, 107,
        336, 296, 334, 293, 300,
        // 코 9개
        168, 197, 5, 4, 75, 97, 2, 326, 290,
        // 눈 12개 (좌6 + 우6)
        33, 160, 158, 133, 153, 144,
        362, 385, 387, 263, 373, 380,
        // 입술 20개
        61, 185, 40, 39, 37, 0, 267, 269, 270, 409,
        291, 375, 321, 405, 314, 17, 84, 181, 91, 146,
        // 동공 2개
        468, 473
    };

    public static class PoseMapping {
        public final boolean isCalc;
        public final int mpIndex;
        public final int calcA;
        public final int calcB;

        private PoseMapping(int mpIndex) {
            this.isCalc = false;
            this.mpIndex = mpIndex;
            this.calcA = -1;
            this.calcB = -1;
        }

        private PoseMapping(int calcA, int calcB) {
            this.isCalc = true;
            this.mpIndex = -1;
            this.calcA = calcA;
            this.calcB = calcB;
        }

        public static PoseMapping direct(int mpIndex) {
            return new PoseMapping(mpIndex);
        }

        public static PoseMapping calc(int calcA, int calcB) {
            return new PoseMapping(calcA, calcB);
        }
    }
}
