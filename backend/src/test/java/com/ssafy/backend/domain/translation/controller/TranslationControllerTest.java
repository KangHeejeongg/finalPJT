package com.ssafy.backend.domain.translation.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;
import static org.springframework.http.MediaType.APPLICATION_JSON;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.ssafy.backend.RestControllerTestSupport;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechAudioServiceResponse;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import com.ssafy.backend.global.client.translation.exception.TranslationClientErrorCode;
import com.ssafy.backend.global.client.translation.exception.TranslationClientException;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class TranslationControllerTest extends RestControllerTestSupport {

    @DisplayName("sign-to-speech 요청이 성공하면 변환 결과를 응답한다")
    @Test
    void sign2speech_success() throws Exception {
        // given
        Sign2SpeechServiceResponse serviceResponse = Sign2SpeechServiceResponse.builder()
                .type("sign_to_speech_result")
                .source("signer")
                .glosses(java.util.List.of("주차"))
                .korean("주차하시겠습니까?")
                .audioUrl("/api/assets/audio/59c485.mp3")
                .audio(Sign2SpeechAudioServiceResponse.builder()
                        .format("mp3")
                        .contentType("audio/mpeg")
                        .url("/api/assets/audio/59c485.mp3")
                        .build())
                .build();
        given(translationService.sign2speech(any())).willReturn(serviceResponse);

        // when & then
        mockMvc.perform(post("/api/translation/sign-to-speech")
                        .contentType(APPLICATION_JSON)
                        .content(createValidRequestJson()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code").value("SUCCESS"))
                .andExpect(jsonPath("$.message").value("요청이 성공했습니다."))
                .andExpect(jsonPath("$.data.type").value("sign_to_speech_result"))
                .andExpect(jsonPath("$.data.source").value("signer"))
                .andExpect(jsonPath("$.data.glosses[0]").value("주차"))
                .andExpect(jsonPath("$.data.korean").value("주차하시겠습니까?"))
                .andExpect(jsonPath("$.data.audio_url").value("/api/assets/audio/59c485.mp3"))
                .andExpect(jsonPath("$.data.audio.format").value("mp3"))
                .andExpect(jsonPath("$.data.audio.content_type").value("audio/mpeg"))
                .andExpect(jsonPath("$.data.audio.url").value("/api/assets/audio/59c485.mp3"));
    }

    @DisplayName("서비스에서 FastAPI 400 예외가 발생하면 BAD_GATEWAY 응답을 반환한다")
    @Test
    void sign2speech_fastapiBadRequest() throws Exception {
        assertServiceExceptionResponse(TranslationClientErrorCode.FASTAPI_BAD_REQUEST);
    }

    @DisplayName("서비스에서 FastAPI 인증 예외가 발생하면 BAD_GATEWAY 응답을 반환한다")
    @Test
    void sign2speech_fastapiUnauthorized() throws Exception {
        assertServiceExceptionResponse(TranslationClientErrorCode.FASTAPI_UNAUTHORIZED);
    }

    @DisplayName("서비스에서 FastAPI 404 예외가 발생하면 BAD_GATEWAY 응답을 반환한다")
    @Test
    void sign2speech_fastapiNotFound() throws Exception {
        assertServiceExceptionResponse(TranslationClientErrorCode.FASTAPI_NOT_FOUND);
    }

    @DisplayName("서비스에서 FastAPI 5xx 예외가 발생하면 BAD_GATEWAY 응답을 반환한다")
    @Test
    void sign2speech_fastapiServerError() throws Exception {
        assertServiceExceptionResponse(TranslationClientErrorCode.FASTAPI_SERVER_ERROR);
    }

    @DisplayName("서비스에서 FastAPI 연결 실패 예외가 발생하면 BAD_GATEWAY 응답을 반환한다")
    @Test
    void sign2speech_fastapiConnectionFailed() throws Exception {
        assertServiceExceptionResponse(TranslationClientErrorCode.FASTAPI_CONNECTION_FAILED);
    }

    private void assertServiceExceptionResponse(TranslationClientErrorCode errorCode) throws Exception {
        // given
        given(translationService.sign2speech(any()))
                .willThrow(new TranslationClientException(errorCode));

        // when & then
        mockMvc.perform(post("/api/translation/sign-to-speech")
                        .contentType(APPLICATION_JSON)
                        .content(createValidRequestJson()))
                .andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.code").value(errorCode.name()))
                .andExpect(jsonPath("$.message").value(errorCode.getMessage()))
                .andExpect(jsonPath("$.data").doesNotExist());
    }

    private String createValidRequestJson() {
        return """
                {
                  "type": "signer_keypoints",
                  "frames": [
                    {
                      "poseLandmarks": [
                        {
                          "x": 0.5,
                          "y": 0.4,
                          "z": 0.0,
                          "visibility": 0.99
                        }
                      ],
                      "leftHandLandmarks": [
                        {
                          "x": 0.5,
                          "y": 0.4,
                          "z": 0.0,
                          "visibility": 0.99
                        }
                      ],
                      "rightHandLandmarks": [
                        {
                          "x": 0.5,
                          "y": 0.4,
                          "z": 0.0,
                          "visibility": 0.99
                        }
                      ],
                      "faceLandmarks": [],
                      "videoWidth": 1280,
                      "videoHeight": 720
                    }
                  ]
                }
                """;
    }
}
