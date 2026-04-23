package com.e104.converter.domain.accuracy.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class PartAccuracyDTO {
    private String part;
    private int totalKeypoints;
    private int matchedKeypoints;
    private double accuracy;
    private double mpjpe;
}
