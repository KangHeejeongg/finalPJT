package com.e104.converter.global.exception;

import org.springframework.http.HttpStatus;

public class FastApiServerException extends FastApiException {

    public FastApiServerException(int rawStatusCode, String message) {
        super(HttpStatus.BAD_GATEWAY, "FASTAPI_SERVER_ERROR_" + rawStatusCode, message);
    }
}
