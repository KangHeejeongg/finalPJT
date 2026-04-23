package com.e104.converter.global.handler;

import com.e104.converter.global.dto.ErrorResponse;
import com.e104.converter.global.exception.FastApiException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@Slf4j
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(FastApiException.class)
    public ResponseEntity<ErrorResponse> handleFastApiException(FastApiException e) {
        log.error("[FastApiException] code={} status={} message={}", e.getCode(), e.getStatus(), e.getMessage());
        ErrorResponse body = ErrorResponse.of(e.getStatus().value(), e.getCode(), e.getMessage());
        return ResponseEntity.status(e.getStatus()).body(body);
    }
}
