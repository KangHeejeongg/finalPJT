package com.e104.converter.domain.accuracy.dto;

import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class FrameComparisonDTO {
    private int labelFrameIndex;
    private int predictedFrameIndex;
    private OpenPoseResponseDTO predicted;
    private OpenPoseResponseDTO label;
}
