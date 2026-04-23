package com.e104.converter.domain.inference.dto;

import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@NoArgsConstructor
@AllArgsConstructor
public class LandmarkDTO {
    private double x;
    private double y;
    private double z;
    private double visibility; // Pose 전용, Hand/Face는 0.0
}
