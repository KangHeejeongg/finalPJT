package com.e104.converter.domain.accuracy.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class VideoAccuracyDTO {
    private String videoName;
    private int mediaPipeFrameCount;
    private int labelFrameCount;
    private int comparedFrameCount;
    private double overallAccuracy;
    private double overallMpjpe;
    private PartAccuracyDTO pose;
    private PartAccuracyDTO face;
    private PartAccuracyDTO leftHand;
    private PartAccuracyDTO rightHand;
    private List<FrameComparisonDTO> comparisonFrames;
}
