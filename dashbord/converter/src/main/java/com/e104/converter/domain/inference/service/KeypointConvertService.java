package com.e104.converter.domain.inference.service;

import com.e104.converter.domain.inference.dto.MediaPipeRequestDTO;
import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import com.e104.converter.domain.inference.dto.RecordRequestDTO;
import com.e104.converter.domain.inference.dto.RecordResponseDTO;
import com.e104.converter.global.converter.MediaPipe2OpenPoseConverterV2;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
@RequiredArgsConstructor
public class KeypointConvertService {

    private final MediaPipe2OpenPoseConverterV2 converter;

    /** 단일 프레임 변환 */
    public OpenPoseResponseDTO convert(MediaPipeRequestDTO request) {
        return converter.convert(request);
    }

    /** 녹화된 전체 프레임 일괄 변환 */
    public RecordResponseDTO convertAll(RecordRequestDTO request) {
        List<OpenPoseResponseDTO> converted = request.getFrames().stream()
                .map(converter::convert)
                .toList();

        return RecordResponseDTO.builder()
                .receivedFrameCount(converted.size())
                .frames(converted)
                .build();
    }
}
