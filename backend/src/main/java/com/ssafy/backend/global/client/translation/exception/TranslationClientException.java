package com.ssafy.backend.global.client.translation.exception;

import com.ssafy.backend.global.exception.GlobalException;

public class TranslationClientException extends GlobalException {

    public TranslationClientException(TranslationClientErrorCode errorCode) {
        super(errorCode);
    }
}
