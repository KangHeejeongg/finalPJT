package com.e104.converter.global.exception;

import org.springframework.http.HttpStatus;

public class FastApiBadRequestException extends FastApiException {

    public FastApiBadRequestException(String message) {
        super(HttpStatus.BAD_REQUEST, "FASTAPI_BAD_REQUEST", message);
    }
}
