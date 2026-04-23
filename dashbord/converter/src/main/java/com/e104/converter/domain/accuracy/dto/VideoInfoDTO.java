package com.e104.converter.domain.accuracy.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class VideoInfoDTO {
    private String name;
    private String fileName;
    private String url;
    private long sizeBytes;
    private int labelFrameCount;
}
