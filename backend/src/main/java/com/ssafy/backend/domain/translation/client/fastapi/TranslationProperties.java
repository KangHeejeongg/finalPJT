package com.ssafy.backend.domain.translation.client.fastapi;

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

    @NotBlank
    private String baseUrl;

    @NotBlank
    private String sign2speechPath;
}
