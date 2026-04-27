package com.ssafy.backend.domain.translation.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;
import static org.mockito.BDDMockito.then;

import com.ssafy.backend.domain.translation.client.fastapi.TranslationClient;
import com.ssafy.backend.domain.translation.client.fastapi.response.Sign2SpeechResponse;
import com.ssafy.backend.domain.translation.converter.MediaPipeToOpenPoseConverter;
import com.ssafy.backend.domain.translation.exception.Sign2SpeechErrorCode;
import com.ssafy.backend.domain.translation.exception.Sign2SpeechException;
import com.ssafy.backend.domain.translation.service.request.Sign2SpeechFrameServiceRequest;
import com.ssafy.backend.domain.translation.service.request.Sign2SpeechServiceRequest;
import com.ssafy.backend.domain.translation.service.response.OpenPoseFrameServiceResponse;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import java.util.Collections;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class TranslationServiceTest {

    @Mock
    private MediaPipeToOpenPoseConverter mediaPipeToOpenPoseConverter;

    @Mock
    private TranslationClient translationClient;

    @InjectMocks
    private TranslationService translationService;

    @Test
    void sign2speech_성공하면_serviceResponse로_변환해_반환한다() {
        Sign2SpeechServiceRequest request = createRequest();
        List<OpenPoseFrameServiceResponse> convertedFrames = List.of(createOpenPoseFrame());
        Sign2SpeechResponse clientResponse = Sign2SpeechResponse.builder()
                .text("안녕하세요")
                .audioBase64("UklGRlQAAABXQVZFZm10IBAAAAABAAEA")
                .confidence(0.98)
                .processingTimeMs(201L)
                .audioMimeType("audio/wav")
                .build();

        given(mediaPipeToOpenPoseConverter.convert(request)).willReturn(convertedFrames);
        given(translationClient.sign2speech(request.getFps(), convertedFrames)).willReturn(clientResponse);

        Sign2SpeechServiceResponse response = translationService.sign2speech(request);

        assertThat(response.getText()).isEqualTo("안녕하세요");
        assertThat(response.getAudioBase64()).isEqualTo("UklGRlQAAABXQVZFZm10IBAAAAABAAEA");
        assertThat(response.getConfidence()).isEqualTo(0.98);
        assertThat(response.getProcessingTimeMs()).isEqualTo(201L);
        assertThat(response.getAudioMimeType()).isEqualTo("audio/wav");

        then(mediaPipeToOpenPoseConverter).should().convert(request);
        then(translationClient).should().sign2speech(request.getFps(), convertedFrames);
    }

    @Test
    void sign2speech_변환기에서_예외가_발생하면_예외를_전파한다() {
        Sign2SpeechServiceRequest request = createRequest();

        given(mediaPipeToOpenPoseConverter.convert(request))
                .willThrow(new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_BAD_REQUEST));

        assertThatThrownBy(() -> translationService.sign2speech(request))
                .isInstanceOf(Sign2SpeechException.class)
                .hasMessage(Sign2SpeechErrorCode.FASTAPI_BAD_REQUEST.getMessage());

        then(mediaPipeToOpenPoseConverter).should().convert(request);
        then(translationClient).shouldHaveNoInteractions();
    }

    @Test
    void sign2speech_client에서_예외가_발생하면_예외를_전파한다() {
        Sign2SpeechServiceRequest request = createRequest();
        List<OpenPoseFrameServiceResponse> convertedFrames = List.of(createOpenPoseFrame());

        given(mediaPipeToOpenPoseConverter.convert(request)).willReturn(convertedFrames);
        given(translationClient.sign2speech(request.getFps(), convertedFrames))
                .willThrow(new Sign2SpeechException(Sign2SpeechErrorCode.FASTAPI_CONNECTION_FAILED));

        assertThatThrownBy(() -> translationService.sign2speech(request))
                .isInstanceOf(Sign2SpeechException.class)
                .hasMessage(Sign2SpeechErrorCode.FASTAPI_CONNECTION_FAILED.getMessage());

        then(mediaPipeToOpenPoseConverter).should().convert(request);
        then(translationClient).should().sign2speech(request.getFps(), convertedFrames);
    }

    private Sign2SpeechServiceRequest createRequest() {
        return Sign2SpeechServiceRequest.builder()
                .fps(30)
                .frameWidth(1280)
                .frameHeight(720)
                .isMirrored(true)
                .frames(List.of(
                        Sign2SpeechFrameServiceRequest.builder()
                                .frameIndex(0)
                                .poseLandmarks(Collections.emptyList())
                                .leftHandLandmarks(Collections.emptyList())
                                .rightHandLandmarks(Collections.emptyList())
                                .faceLandmarks(Collections.emptyList())
                                .build()
                ))
                .build();
    }

    private OpenPoseFrameServiceResponse createOpenPoseFrame() {
        return OpenPoseFrameServiceResponse.builder()
                .version(1.2)
                .people(List.of(
                        OpenPoseFrameServiceResponse.OpenPosePerson.builder()
                                .poseKeypoints2d(List.of(100.0, 200.0, 0.95))
                                .handLeftKeypoints2d(List.of(110.0, 210.0, 1.0))
                                .handRightKeypoints2d(List.of(0.0, 0.0, 0.0))
                                .faceKeypoints2d(List.of(120.0, 220.0, 1.0))
                                .poseKeypoints3d(List.of())
                                .faceKeypoints3d(List.of())
                                .handLeftKeypoints3d(List.of())
                                .handRightKeypoints3d(List.of())
                                .build()
                ))
                .build();
    }
}
