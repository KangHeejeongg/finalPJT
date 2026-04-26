package com.ssafy.backend.domain.sign2speech.exception;

import com.ssafy.backend.global.exception.GlobalException;

public class Sign2SpeechException extends GlobalException {

    public Sign2SpeechException(Sign2SpeechErrorCode errorCode) {
        super(errorCode);
    }
}
