package com.ssafy.backend.global.client.translation;

import jakarta.validation.constraints.NotBlank;
import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

@Getter
@Setter
@Validated
@ConfigurationProperties(prefix = "sign2speech.fastapi")
public class TranslationProperties {

    // FastAPI 서버의 호스트 주소. 예: http://localhost:8000, https://runpod-xxx.runpod.net
    @NotBlank
    private String baseUrl;

    // sign-to-speech 추론 요청을 보낼 FastAPI 경로. baseUrl 뒤에 붙여 POST 호출.
    @NotBlank
    private String sign2speechPath;

    // 생성된 mp3 파일을 조회할 FastAPI static audio 경로. baseUrl 뒤에 붙여 GET 호출.
    @NotBlank
    private String audioAssetPath;

    // speech-to-sign 오디오 업로드 요청을 보낼 FastAPI 경로. baseUrl 뒤에 붙여 POST 호출.
    @NotBlank
    private String speech2signAudioPath;
}
