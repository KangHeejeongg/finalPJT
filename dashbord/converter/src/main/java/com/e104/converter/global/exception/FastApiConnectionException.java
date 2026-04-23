package com.e104.converter.global.exception;

import org.springframework.http.HttpStatus;

public class FastApiConnectionException extends FastApiException {

    public FastApiConnectionException(String message) {
        super(HttpStatus.SERVICE_UNAVAILABLE, "FASTAPI_CONNECTION_ERROR", message);
    }
}
