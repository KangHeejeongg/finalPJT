package com.ssafy.backend.domain.translation.controller.request;

import com.ssafy.backend.domain.translation.service.request.Sign2SpeechServiceRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotEmpty;
import java.util.List;
import lombok.Getter;
import lombok.NoArgsConstructor;

@Getter
@NoArgsConstructor
public class Sign2SpeechRequest {

    @Min(1)
    private int fps;

    @Min(1)
    private int frameWidth;

    @Min(1)
    private int frameHeight;

    private boolean isMirrored;

    @Valid
    @NotEmpty(message = "frames는 비어 있을 수 없습니다.")
    private List<Sign2SpeechFrameRequest> frames;

    public Sign2SpeechServiceRequest toServiceRequest() {
        return Sign2SpeechServiceRequest.builder()
                .fps(fps)
                .frameWidth(frameWidth)
                .frameHeight(frameHeight)
                .isMirrored(isMirrored)
                .frames(frames.stream().map(Sign2SpeechFrameRequest::toServiceRequest).toList())
                .build();
    }
}
