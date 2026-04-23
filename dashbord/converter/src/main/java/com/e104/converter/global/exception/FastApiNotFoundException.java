package com.e104.converter.global.exception;

import org.springframework.http.HttpStatus;

public class FastApiNotFoundException extends FastApiException {

    public FastApiNotFoundException(String message) {
        super(HttpStatus.NOT_FOUND, "FASTAPI_NOT_FOUND", message);
    }
}
