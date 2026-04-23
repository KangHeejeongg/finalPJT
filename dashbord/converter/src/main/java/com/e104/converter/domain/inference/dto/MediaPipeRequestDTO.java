package com.e104.converter.domain.inference.dto;

import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@NoArgsConstructor
@AllArgsConstructor
public class MediaPipeRequestDTO {
    private List<LandmarkDTO> poseLandmarks;
    private List<LandmarkDTO> leftHandLandmarks;
    private List<LandmarkDTO> rightHandLandmarks;
    private List<LandmarkDTO> faceLandmarks;
    private int videoWidth;
    private int videoHeight;
}
