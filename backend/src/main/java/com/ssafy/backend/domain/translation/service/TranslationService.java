package com.ssafy.backend.domain.translation.service;

import com.ssafy.backend.domain.translation.client.fastapi.TranslationClient;
import com.ssafy.backend.domain.translation.client.fastapi.response.Sign2SpeechResponse;
import com.ssafy.backend.domain.translation.converter.MediaPipeToOpenPoseConverter;
import com.ssafy.backend.domain.translation.service.request.Sign2SpeechServiceRequest;
import com.ssafy.backend.domain.translation.service.response.OpenPoseFrameServiceResponse;
import com.ssafy.backend.domain.translation.service.response.Sign2SpeechServiceResponse;
import java.util.List;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

@Service
@Slf4j
@RequiredArgsConstructor
public class TranslationService {

    private final MediaPipeToOpenPoseConverter mediaPipeToOpenPoseConverter;
    private final TranslationClient translationClient;

    public Sign2SpeechServiceResponse sign2speech(Sign2SpeechServiceRequest request) {
        log.debug("sign2speech 시작 - fps={}, frameWidth={}, frameHeight={}, frameCount={}",
                request.getFps(),
                request.getFrameWidth(),
                request.getFrameHeight(),
                request.getFrames() != null ? request.getFrames().size() : 0);

        long convertStartAt = System.currentTimeMillis();
        List<OpenPoseFrameServiceResponse> openPoseFrames = mediaPipeToOpenPoseConverter.convert(request);
        long convertElapsedMs = System.currentTimeMillis() - convertStartAt;
        log.debug("MediaPipe -> OpenPose 변환 완료 - frameCount={}, elapsedMs={}",
                openPoseFrames.size(),
                convertElapsedMs);

        long apiCallStartAt = System.currentTimeMillis();
        Sign2SpeechResponse response = translationClient.sign2speech(request.getFps(), openPoseFrames);
        long apiCallElapsedMs = System.currentTimeMillis() - apiCallStartAt;
        log.debug("FastAPI sign2speech 호출 완료 - elapsedMs={}", apiCallElapsedMs);

        log.debug("sign2speech 종료 - textLength={}, hasAudio={}",
                response.getText() != null ? response.getText().length() : 0,
                response.getAudioBase64() != null && !response.getAudioBase64().isBlank());

        return Sign2SpeechServiceResponse.from(response);
    }
}
