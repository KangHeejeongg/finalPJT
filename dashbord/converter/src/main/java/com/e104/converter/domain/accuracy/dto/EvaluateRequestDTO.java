package com.e104.converter.domain.accuracy.dto;

import com.e104.converter.domain.inference.dto.MediaPipeRequestDTO;
import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@NoArgsConstructor
@AllArgsConstructor
public class EvaluateRequestDTO {
    private String videoName;
    private List<MediaPipeRequestDTO> frames;
}
