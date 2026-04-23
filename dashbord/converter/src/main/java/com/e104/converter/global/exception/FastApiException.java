package com.e104.converter.global.exception;

import org.springframework.http.HttpStatus;

public class FastApiException extends RuntimeException {

    private final HttpStatus status;
    private final String code;

    public FastApiException(HttpStatus status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public HttpStatus getStatus() { return status; }
    public String getCode()       { return code; }
}
