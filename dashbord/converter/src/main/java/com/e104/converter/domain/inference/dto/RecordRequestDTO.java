package com.e104.converter.domain.inference.dto;

import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@NoArgsConstructor
@AllArgsConstructor
public class RecordRequestDTO {

    /** 녹화 중 수집한 프레임 목록 (프레임당 MediaPipe 원본 landmarks) */
    private List<MediaPipeRequestDTO> frames;
}
