package com.e104.converter.domain.inference.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class RecordResponseDTO {

    /** 수신한 총 프레임 수 */
    private int receivedFrameCount;

    /** 프레임별 OpenPose 변환 결과 */
    private List<OpenPoseResponseDTO> frames;
}
