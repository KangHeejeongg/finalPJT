package com.e104.converter.domain.inference.controller;

import com.e104.converter.domain.inference.dto.MediaPipeRequestDTO;
import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import com.e104.converter.domain.inference.dto.RecordRequestDTO;
import com.e104.converter.domain.inference.dto.RecordResponseDTO;
import com.e104.converter.domain.inference.service.KeypointConvertService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@Slf4j
@RequestMapping("/api/keypoint")
@RequiredArgsConstructor
public class KeypointController {

    private final KeypointConvertService keypointConvertService;

    /**
     * POST /api/keypoint/convert
     *
     * MediaPipe Holistic 결과를 OpenPose 1.3 포맷으로 변환한다.
     *
     * Request:  MediaPipe landmarks (pose 33개, hand 21개×2, face 478개) + 영상 해상도
     * Response: OpenPose JSON (pose 25개, hand 21개×2, face 70개)
     */
    @PostMapping("/convert")
    public ResponseEntity<OpenPoseResponseDTO> convert(@RequestBody MediaPipeRequestDTO request) {
        OpenPoseResponseDTO response = keypointConvertService.convert(request);
        return ResponseEntity.ok(response);
    }

    /**
     * POST /api/keypoint/record
     * 녹화된 전체 프레임(MediaPipe 원본)을 수신하여 OpenPose로 일괄 변환
     *
     * Request:  { frames: [ { poseLandmarks, leftHandLandmarks, rightHandLandmarks, faceLandmarks, videoWidth, videoHeight }, ... ] }
     * Response: { receivedFrameCount: N, frames: [ OpenPoseResponseDTO, ... ] }
     */
    @PostMapping("/record")
    public ResponseEntity<RecordResponseDTO> record(@RequestBody RecordRequestDTO request) {
        log.info("record 요청 - 프레임 수: {}", request.getFrames().size());
        log.info("convert 요청");
        long startMs = System.currentTimeMillis();
        RecordResponseDTO response = keypointConvertService.convertAll(request);
        log.info("convert 완료: {} ms", System.currentTimeMillis() - startMs);
        return ResponseEntity.ok(response);
    }
}
