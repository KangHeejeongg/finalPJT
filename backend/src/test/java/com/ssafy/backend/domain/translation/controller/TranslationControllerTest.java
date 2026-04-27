package com.ssafy.backend.domain.translation.controller;

import static org.mockito.BDDMockito.given;
import static org.springframework.http.MediaType.APPLICATION_JSON;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultHandlers.print;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.ssafy.backend.RestControllerTestSupport;
import com.ssafy.backend.domain.translation.exception.Sign2SpeechErrorCode;
import com.ssafy.backend.domain.translation.exception.Sign2SpeechException;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.EnumSource;

class TranslationControllerTest extends RestControllerTestSupport {

    @Test
    void sign2speech_요청이_성공하면_공통_응답으로_반환한다() throws Exception {
        given(translationService.sign2speech(org.mockito.ArgumentMatchers.any()))
                .willReturn(Sign2SpeechServiceResponse.builder()
                        .text("안녕하세요")
                        .audioBase64("UklGRlQAAABXQVZFZm10IBAAAAABAAEA")
                        .confidence(0.9734)
                        .processingTimeMs(187L)
                        .audioMimeType("audio/wav")
                        .build());

        String requestBody = objectMapper.writeValueAsString(createValidRequestBody());

        mockMvc.perform(post("/sign2speech")
                        .contentType(APPLICATION_JSON)
                        .content(requestBody))
                .andDo(print())
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code").value("SUCCESS"))
                .andExpect(jsonPath("$.message").value("요청이 성공했습니다."))
                .andExpect(jsonPath("$.data.text").value("안녕하세요"))
                .andExpect(jsonPath("$.data.audioBase64").value("UklGRlQAAABXQVZFZm10IBAAAAABAAEA"))
                .andExpect(jsonPath("$.data.confidence").value(0.9734))
                .andExpect(jsonPath("$.data.processingTimeMs").value(187))
                .andExpect(jsonPath("$.data.audioMimeType").value("audio/wav"));
    }

    @Test
    void sign2speech_frames가_비어있으면_검증_예외를_반환한다() throws Exception {
        String requestBody = objectMapper.writeValueAsString(createInvalidRequestBodyWithEmptyFrames());

        mockMvc.perform(post("/sign2speech")
                        .contentType(APPLICATION_JSON)
                        .content(requestBody))
                .andDo(print())
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"))
                .andExpect(jsonPath("$.message").value("frames는 비어 있을 수 없습니다."))
                .andExpect(jsonPath("$.data").doesNotExist());
    }

    @ParameterizedTest
    @CsvSource({
            "0, 1280, 720, 'must be greater than or equal to 1'",
            "30, 0, 720, 'must be greater than or equal to 1'",
            "30, 1280, 0, 'must be greater than or equal to 1'"
    })
    void sign2speech_최상위_숫자값이_유효하지_않으면_검증_예외를_반환한다(
            int fps,
            int frameWidth,
            int frameHeight,
            String expectedMessage
    ) throws Exception {
        String requestBody = objectMapper.writeValueAsString(Map.of(
                "fps", fps,
                "frameWidth", frameWidth,
                "frameHeight", frameHeight,
                "isMirrored", true,
                "frames", List.of(
                        Map.of(
                                "frameIndex", 0,
                                "poseLandmarks", List.of(),
                                "leftHandLandmarks", List.of(),
                                "rightHandLandmarks", List.of(),
                                "faceLandmarks", List.of()
                        )
                )
        ));

        assertValidationError(requestBody, expectedMessage);
    }

    @Test
    void sign2speech_frameIndex가_음수면_검증_예외를_반환한다() throws Exception {
        Map<String, Object> requestBody = createValidRequestBody();
        List<Map<String, Object>> frames = List.of(
                Map.of(
                        "frameIndex", -1,
                        "poseLandmarks", List.of(),
                        "leftHandLandmarks", List.of(),
                        "rightHandLandmarks", List.of(),
                        "faceLandmarks", List.of()
                )
        );
        requestBody.put("frames", frames);

        assertValidationError(
                objectMapper.writeValueAsString(requestBody),
                "must be greater than or equal to 0"
        );
    }

    @ParameterizedTest
    @CsvSource({
            "11.0, 0.0, 0.0, 1.0, 'must be less than or equal to 10.0'",
            "-11.0, 0.0, 0.0, 1.0, 'must be greater than or equal to -10.0'",
            "0.0, 11.0, 0.0, 1.0, 'must be less than or equal to 10.0'",
            "0.0, 0.0, 11.0, 1.0, 'must be less than or equal to 10.0'",
            "0.0, 0.0, 0.0, -0.1, 'must be greater than or equal to 0.0'",
            "0.0, 0.0, 0.0, 1.1, 'must be less than or equal to 1.0'"
    })
    void sign2speech_landmark값이_유효하지_않으면_검증_예외를_반환한다(
            double x,
            double y,
            double z,
            double visibility,
            String expectedMessage
    ) throws Exception {
        Map<String, Object> requestBody = createValidRequestBody();
        List<Map<String, Object>> frames = List.of(
                Map.of(
                        "frameIndex", 0,
                        "poseLandmarks", List.of(
                                Map.of(
                                        "x", x,
                                        "y", y,
                                        "z", z,
                                        "visibility", visibility
                                )
                        ),
                        "leftHandLandmarks", List.of(),
                        "rightHandLandmarks", List.of(),
                        "faceLandmarks", List.of()
                )
        );
        requestBody.put("frames", frames);

        assertValidationError(objectMapper.writeValueAsString(requestBody), expectedMessage);
    }

    @ParameterizedTest
    @EnumSource(Sign2SpeechErrorCode.class)
    void sign2speech_service예외가_발생하면_공통_예외_응답으로_반환한다(Sign2SpeechErrorCode errorCode) throws Exception {
        given(translationService.sign2speech(org.mockito.ArgumentMatchers.any()))
                .willThrow(new Sign2SpeechException(errorCode));

        String requestBody = objectMapper.writeValueAsString(createValidRequestBody());

        mockMvc.perform(post("/sign2speech")
                        .contentType(APPLICATION_JSON)
                        .content(requestBody))
                .andDo(print())
                .andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.code").value(errorCode.name()))
                .andExpect(jsonPath("$.message").value(errorCode.getMessage()))
                .andExpect(jsonPath("$.data").doesNotExist());
    }

    private Map<String, Object> createValidRequestBody() {
        return new HashMap<>(Map.of(
                "fps", 30,
                "frameWidth", 1280,
                "frameHeight", 720,
                "isMirrored", true,
                "frames", List.of(
                        Map.of(
                                "frameIndex", 0,
                                "poseLandmarks", List.of(),
                                "leftHandLandmarks", List.of(),
                                "rightHandLandmarks", List.of(),
                                "faceLandmarks", List.of()
                        )
                )
        ));
    }

    private Map<String, Object> createInvalidRequestBodyWithEmptyFrames() {
        return Map.of(
                "fps", 30,
                "frameWidth", 1280,
                "frameHeight", 720,
                "isMirrored", true,
                "frames", List.of()
        );
    }

    private void assertValidationError(String requestBody, String expectedMessage) throws Exception {
        mockMvc.perform(post("/sign2speech")
                        .contentType(APPLICATION_JSON)
                        .content(requestBody))
                .andDo(print())
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"))
                .andExpect(jsonPath("$.message").value(expectedMessage))
                .andExpect(jsonPath("$.data").doesNotExist());
    }
}
