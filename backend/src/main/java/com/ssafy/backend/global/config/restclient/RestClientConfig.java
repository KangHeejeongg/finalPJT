package com.ssafy.backend.global.config.restclient;

import com.ssafy.backend.global.client.translation.TranslationProperties;
import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.client.RestClient;

@Configuration
@RequiredArgsConstructor
public class RestClientConfig {

    private final TranslationProperties translationProperties;

    @Bean
    public RestClient translationRestClient(RestClient.Builder builder) {
        return builder
                .baseUrl(translationProperties.getBaseUrl())
                .build();
    }
}
