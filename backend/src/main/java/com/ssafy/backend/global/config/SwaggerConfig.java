package com.ssafy.backend.global.config;

import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Contact;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.media.ObjectSchema;
import io.swagger.v3.oas.models.media.Schema;
import io.swagger.v3.oas.models.servers.Server;
import java.util.List;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class SwaggerConfig {

    @Bean
    public OpenAPI translationOpenAPI() {
        return new OpenAPI()
                // Swagger UI top-level API metadata
                .info(new Info()
                        .title("S14P31E104 Translation Backend API")
                        .description("""
                                Spring gateway API for sign-to-speech and speech-to-sign translation.
                                All responses follow the common ApiResponse wrapper.
                                """)
                        .version("v1")
                        .contact(new Contact()
                                .name("S14P31E104 Backend Team")))
                // Server entries shown in Swagger UI
                .servers(List.of(
                        new Server()
                                .url("http://localhost:8080")
                                .description("Local development server"),
                        new Server()
                                .url("/")
                                .description("Current deployment server")
                ))
                // Common schemas reused across endpoint documentation
                .components(new Components()
                        .addSchemas("ApiResponse", createApiResponseSchema())
                        .addSchemas("ApiErrorResponse", createApiErrorResponseSchema()));
    }

    private Schema<?> createApiResponseSchema() {
        return new ObjectSchema()
                // Application-level success code
                .addProperty("code", new Schema<String>()
                        .type("string")
                        .example("SUCCESS")
                        .description("Application-level result code"))
                // Human-readable success message
                .addProperty("message", new Schema<String>()
                        .type("string")
                        .example("요청이 성공했습니다.")
                        .description("Human-readable result message"))
                // Generic payload slot wrapped by ApiResponse<T>
                .addProperty("data", new ObjectSchema()
                        .nullable(true)
                        .description("Response payload"));
    }

    private Schema<?> createApiErrorResponseSchema() {
        return new ObjectSchema()
                // Application-level error code
                .addProperty("code", new Schema<String>()
                        .type("string")
                        .example("VALIDATION_ERROR")
                        .description("Application-level error code"))
                // Human-readable error message
                .addProperty("message", new Schema<String>()
                        .type("string")
                        .example("입력값이 올바르지 않습니다.")
                        .description("Error message"))
                // Error responses return null data in this project
                .addProperty("data", new ObjectSchema()
                        .nullable(true)
                        .example(null)
                        .description("Always null for error responses"));
    }
}
