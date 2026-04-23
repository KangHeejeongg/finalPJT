package com.e104.converter.domain.accuracy.controller;

import com.e104.converter.domain.accuracy.dto.AccuracyReportDTO;
import com.e104.converter.domain.accuracy.dto.EvaluateRequestDTO;
import com.e104.converter.domain.accuracy.dto.VideoAccuracyDTO;
import com.e104.converter.domain.accuracy.dto.VideoInfoDTO;
import com.e104.converter.domain.accuracy.service.AccuracyService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/accuracy")
@RequiredArgsConstructor
public class AccuracyController {

    private final AccuracyService accuracyService;

    @GetMapping("/videos")
    public ResponseEntity<List<VideoInfoDTO>> videos() {
        return ResponseEntity.ok(accuracyService.getVideos());
    }

    @PostMapping("/evaluate")
    public ResponseEntity<VideoAccuracyDTO> evaluate(@RequestBody EvaluateRequestDTO request) {
        return ResponseEntity.ok(accuracyService.evaluate(request));
    }

    @PostMapping("/summary")
    public ResponseEntity<AccuracyReportDTO> summary(@RequestBody List<VideoAccuracyDTO> videos) {
        return ResponseEntity.ok(accuracyService.summarize(videos));
    }
}
