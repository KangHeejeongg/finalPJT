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
public class AccuracyReportDTO {
    private AccuracySummaryDTO summary;
    private List<VideoAccuracyDTO> videos;
}
