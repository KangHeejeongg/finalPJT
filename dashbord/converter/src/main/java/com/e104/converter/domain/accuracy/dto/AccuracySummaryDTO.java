package com.e104.converter.domain.accuracy.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AccuracySummaryDTO {
    private int videoCount;
    private double overallAccuracy;
    private double overallMpjpe;
    private double poseAccuracy;
    private double faceAccuracy;
    private double leftHandAccuracy;
    private double rightHandAccuracy;
}
