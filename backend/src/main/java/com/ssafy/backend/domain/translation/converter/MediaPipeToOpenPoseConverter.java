package com.ssafy.backend.domain.translation.converter;

import com.ssafy.backend.domain.translation.service.request.Sign2SpeechServiceRequest;
import com.ssafy.backend.domain.translation.service.response.OpenPoseFrameServiceResponse;
import java.util.List;

public interface MediaPipeToOpenPoseConverter {

    List<OpenPoseFrameServiceResponse> convert(Sign2SpeechServiceRequest request);
}
