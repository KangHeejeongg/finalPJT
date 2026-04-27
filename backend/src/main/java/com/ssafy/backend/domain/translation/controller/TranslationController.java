package com.ssafy.backend.domain.translation.controller;

import com.ssafy.backend.domain.translation.controller.request.Sign2SpeechRequest;
import com.ssafy.backend.domain.translation.controller.response.TranslationResponse;
import com.ssafy.backend.domain.translation.service.TranslationService;
import com.ssafy.backend.domain.translation.service.request.Sign2SpeechServiceRequest;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import com.ssafy.backend.global.response.ApiResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequiredArgsConstructor
public class TranslationController {

    private final TranslationService translationService;

    @PostMapping("/sign2speech")
    public ResponseEntity<ApiResponse<TranslationResponse>> sign2speech(
            @RequestBody @Valid Sign2SpeechRequest request
    ) {
        Sign2SpeechServiceResponse serviceResponse = translationService.sign2speech(request.toServiceRequest());
        return ResponseEntity.ok(ApiResponse.success(TranslationResponse.from(serviceResponse)));
    }
}
