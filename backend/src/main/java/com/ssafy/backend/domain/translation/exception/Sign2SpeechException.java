package com.ssafy.backend.domain.translation.exception;

import com.ssafy.backend.global.exception.GlobalException;

public class Sign2SpeechException extends GlobalException {

    public Sign2SpeechException(Sign2SpeechErrorCode errorCode) {
        super(errorCode);
    }
}
