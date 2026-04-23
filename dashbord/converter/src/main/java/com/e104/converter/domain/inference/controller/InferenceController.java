package com.e104.converter.domain.inference.controller;

import com.e104.converter.domain.inference.dto.MediaPipeRequestDTO;
import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import com.e104.converter.domain.inference.dto.RecordRequestDTO;
import com.e104.converter.domain.inference.dto.RecordResponseDTO;
import com.e104.converter.domain.inference.service.KeypointConvertService;
import com.e104.converter.global.client.FastApiClient;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/inference")
@RequiredArgsConstructor
public class InferenceController {

    private final KeypointConvertService keypointConvertService;
    private final FastApiClient fastApiClient;

    /**
     * POST /api/inference
     * 단일 프레임 MediaPipe 데이터를 OpenPose로 변환 후 FastAPI 추론 서버로 전송한다.
     */
    @PostMapping
    public ResponseEntity<Object> inference(@RequestBody MediaPipeRequestDTO request) {
        OpenPoseResponseDTO openPoseData = keypointConvertService.convert(request);
        Object result = fastApiClient.inference(openPoseData);
        return ResponseEntity.ok(result);
    }

    /**
     * POST /api/inference/record
     * 녹화된 전체 프레임 시퀀스를 OpenPose로 변환 후 FastAPI 수어 분류 모델에 전송한다.
     */
    @PostMapping("/record")
    public ResponseEntity<Object> inferenceRecord(@RequestBody RecordRequestDTO request) {
        RecordResponseDTO converted = keypointConvertService.convertAll(request);
        Object result = fastApiClient.inferenceAll(converted.getFrames());
        return ResponseEntity.ok(result);
    }
}
