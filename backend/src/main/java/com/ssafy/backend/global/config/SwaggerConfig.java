package com.ssafy.backend.global.config;

import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.PathItem;
import io.swagger.v3.oas.models.examples.Example;
import io.swagger.v3.oas.models.info.Contact;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.media.Content;
import io.swagger.v3.oas.models.media.MediaType;
import io.swagger.v3.oas.models.media.ObjectSchema;
import io.swagger.v3.oas.models.media.Schema;
import io.swagger.v3.oas.models.parameters.RequestBody;
import io.swagger.v3.oas.models.responses.ApiResponse;
import io.swagger.v3.oas.models.responses.ApiResponses;
import io.swagger.v3.oas.models.servers.Server;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springdoc.core.customizers.OpenApiCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class SwaggerConfig {

    @Bean
    public OpenAPI translationOpenAPI() {
        return new OpenAPI()
                .info(new Info()
                        .title("S14P31E104 Translation Backend API")
                        .description("""
                                Spring gateway API for sign-to-speech and speech-to-sign translation.
                                All responses follow the common ApiResponse wrapper.
                                """)
                        .version("v1")
                        .contact(new Contact()
                                .name("S14P31E104 Backend Team")))
                .servers(List.of(
                        new Server()
                                .url("http://localhost:8080")
                                .description("Local development server"),
                        new Server()
                                .url("/")
                                .description("Current deployment server")
                ))
                .components(new Components()
                        .addSchemas("ApiResponse", createApiResponseSchema())
                        .addSchemas("ApiErrorResponse", createApiErrorResponseSchema())
                        .addSchemas("Sign2SpeechApiResponse", createSign2SpeechApiResponseSchema()));
    }

    @Bean
    public OpenApiCustomizer sign2SpeechOpenApiCustomizer() {
        return openApi -> {
            ensureComponentSchemas(openApi);

            if (openApi.getPaths() == null) {
                return;
            }

            PathItem pathItem = openApi.getPaths().get("/api/translation/sign-to-speech");
            if (pathItem == null || pathItem.getPost() == null) {
                return;
            }

            pathItem.getPost()
                    .summary("Sign to speech translation")
                    .description("Receives a MediaPipe keypoint frame sequence and returns recognized glosses, Korean text, and a proxy audio URL.")
                    .requestBody(createSign2SpeechRequestBody())
                    .responses(createSign2SpeechResponses());
        };
    }

    private void ensureComponentSchemas(OpenAPI openApi) {
        if (openApi.getComponents() == null) {
            openApi.setComponents(new Components());
        }

        Map<String, Schema> schemas = openApi.getComponents().getSchemas();
        if (schemas == null) {
            openApi.getComponents().setSchemas(new LinkedHashMap<>());
            schemas = openApi.getComponents().getSchemas();
        }

        schemas.putIfAbsent("ApiResponse", createApiResponseSchema());
        schemas.putIfAbsent("ApiErrorResponse", createApiErrorResponseSchema());
        schemas.putIfAbsent("Sign2SpeechApiResponse", createSign2SpeechApiResponseSchema());
    }

    private RequestBody createSign2SpeechRequestBody() {
        return new RequestBody()
                .required(true)
                .description("MediaPipe keypoint sequence for sign-to-speech translation")
                .content(new Content().addMediaType(
                        org.springframework.http.MediaType.APPLICATION_JSON_VALUE,
                        new MediaType()
                                .schema(new Schema<>().$ref("#/components/schemas/Sign2SpeechRequest"))
                                .addExamples("default", new Example().value(createSign2SpeechRequestExample()))
                ));
    }

    private ApiResponses createSign2SpeechResponses() {
        return new ApiResponses()
                .addApiResponse("200", new ApiResponse()
                        .description("Sign-to-speech translation completed successfully")
                        .content(new Content().addMediaType(
                                org.springframework.http.MediaType.APPLICATION_JSON_VALUE,
                                new MediaType()
                                        .schema(new Schema<>().$ref("#/components/schemas/Sign2SpeechApiResponse"))
                                        .addExamples("success", new Example().value(createSign2SpeechSuccessExample()))
                        )))
                .addApiResponse("400", new ApiResponse()
                        .description("Invalid request payload")
                        .content(new Content().addMediaType(
                                org.springframework.http.MediaType.APPLICATION_JSON_VALUE,
                                new MediaType()
                                        .schema(new Schema<>().$ref("#/components/schemas/ApiErrorResponse"))
                                        .addExamples("validation", new Example().value(createValidationErrorExample()))
                        )))
                .addApiResponse("502", new ApiResponse()
                        .description("FastAPI translation server error")
                        .content(new Content().addMediaType(
                                org.springframework.http.MediaType.APPLICATION_JSON_VALUE,
                                new MediaType()
                                        .schema(new Schema<>().$ref("#/components/schemas/ApiErrorResponse"))
                                        .addExamples("fastapi", new Example().value(createFastApiErrorExample()))
                        )));
    }

    private Schema<?> createApiResponseSchema() {
        return new ObjectSchema()
                .addProperty("code", new Schema<String>()
                        .type("string")
                        .example("SUCCESS")
                        .description("Application-level result code"))
                .addProperty("message", new Schema<String>()
                        .type("string")
                        .example("요청이 성공했습니다.")
                        .description("Human-readable result message"))
                .addProperty("data", new ObjectSchema()
                        .nullable(true)
                        .description("Response payload"));
    }

    private Schema<?> createApiErrorResponseSchema() {
        return new ObjectSchema()
                .addProperty("code", new Schema<String>()
                        .type("string")
                        .example("VALIDATION_ERROR")
                        .description("Application-level error code"))
                .addProperty("message", new Schema<String>()
                        .type("string")
                        .example("입력값이 올바르지 않습니다.")
                        .description("Error message"))
                .addProperty("data", new ObjectSchema()
                        .nullable(true)
                        .example(null)
                        .description("Always null for error responses"));
    }

    private Schema<?> createSign2SpeechApiResponseSchema() {
        return new ObjectSchema()
                .addProperty("code", new Schema<String>()
                        .type("string")
                        .example("SUCCESS"))
                .addProperty("message", new Schema<String>()
                        .type("string")
                        .example("요청이 성공했습니다."))
                .addProperty("data", new Schema<>().$ref("#/components/schemas/Sign2SpeechResponse"));
    }

    private Map<String, Object> createSign2SpeechRequestExample() {
        Map<String, Object> landmark = new LinkedHashMap<>();
        landmark.put("x", 0.5);
        landmark.put("y", 0.18);
        landmark.put("z", 0.0);
        landmark.put("visibility", 0.99);

        Map<String, Object> frame = new LinkedHashMap<>();
        frame.put("poseLandmarks", List.of(landmark));
        frame.put("leftHandLandmarks", List.of(landmark));
        frame.put("rightHandLandmarks", List.of(landmark));
        frame.put("faceLandmarks", List.of());
        frame.put("videoWidth", 1280);
        frame.put("videoHeight", 720);

        Map<String, Object> request = new LinkedHashMap<>();
        request.put("type", "signer_keypoints");
        request.put("frames", List.of(frame));
        return request;
    }

    private Map<String, Object> createSign2SpeechSuccessExample() {
        Map<String, Object> audio = new LinkedHashMap<>();
        audio.put("format", "mp3");
        audio.put("content_type", "audio/mpeg");
        audio.put("url", "/api/assets/audio/59c4857720354182a2dbc00fe9dcb83c.mp3");

        Map<String, Object> data = new LinkedHashMap<>();
        data.put("type", "sign_to_speech_result");
        data.put("source", "signer");
        data.put("glosses", List.of("주스"));
        data.put("korean", "주스 드시겠습니까?");
        data.put("audio_url", "/api/assets/audio/59c4857720354182a2dbc00fe9dcb83c.mp3");
        data.put("audio", audio);

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("code", "SUCCESS");
        response.put("message", "요청이 성공했습니다.");
        response.put("data", data);
        return response;
    }

    private Map<String, Object> createValidationErrorExample() {
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("code", "VALIDATION_ERROR");
        response.put("message", "frames must not be empty.");
        response.put("data", null);
        return response;
    }

    private Map<String, Object> createFastApiErrorExample() {
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("code", "FASTAPI_SERVER_ERROR");
        response.put("message", "번역 서버 처리 중 오류가 발생했습니다.");
        response.put("data", null);
        return response;
    }
}
