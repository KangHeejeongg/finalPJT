package com.ssafy.backend.domain.translation.service;

import com.ssafy.backend.domain.translation.service.response.AudioAssetServiceResponse;
import com.ssafy.backend.global.client.translation.TranslationClient;
import com.ssafy.backend.global.client.translation.response.AudioAssetResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
public class TranslationAssetService {

    private final TranslationClient translationClient;

    public AudioAssetServiceResponse getAudioAsset(String fileName) {
        AudioAssetResponse response = translationClient.getAudioAsset(fileName);
        return AudioAssetServiceResponse.from(response);
    }
}
