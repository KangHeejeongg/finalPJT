from __future__ import annotations


class ServiceError(Exception):
    """서비스 계층 예외의 기본 클래스."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str,
        source: str,
        stage: str,
        status_code: int,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.source = source
        self.stage = stage
        self.status_code = status_code


class GlossInputEmptyError(ServiceError):
    """정제된 gloss 입력 문자열이 비어 있을 때 발생한다."""

    def __init__(
        self,
        message: str = "gloss 입력이 비어 있습니다.",
        *,
        error_code: str = "GLOSS_INPUT_EMPTY",
        source: str = "sign_to_speech",
        stage: str = "gloss_to_speech",
        status_code: int = 400,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )


class FrameInputEmptyError(ServiceError):
    """정제된 프레임 입력 리스트가 비어 있을 때 발생한다."""

    def __init__(
        self,
        message: str = "프레임 입력이 비어 있습니다.",
        *,
        error_code: str = "FRAME_INPUT_EMPTY",
        source: str = "sign_to_speech",
        stage: str = "frames_to_speech",
        status_code: int = 400,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )


class KeypointInputEmptyError(ServiceError):
    """추출된 keypoint 데이터가 비어 있을 때 발생한다."""

    def __init__(
        self,
        message: str = "추출된 keypoint 데이터가 없습니다.",
        *,
        error_code: str = "KEYPOINT_INPUT_EMPTY",
        source: str = "sign_to_speech",
        stage: str = "keypoints_to_speech",
        status_code: int = 422,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )


class KeypointShapeInvalidError(ServiceError):
    """keypoint 데이터의 shape이 예상과 다를 때 발생한다."""

    def __init__(
        self,
        message: str = "keypoint 데이터 형식이 올바르지 않습니다.",
        *,
        error_code: str = "KEYPOINT_SHAPE_INVALID",
        source: str = "sign_to_speech",
        stage: str = "keypoints_to_speech",
        status_code: int = 422,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )


class TranslationFailedError(ServiceError):
    """gloss를 평문으로 번역했지만 사용할 수 있는 결과가 없을 때 발생한다."""

    def __init__(
        self,
        message: str = "gloss를 평문으로 번역하지 못했습니다.",
        *,
        error_code: str = "TRANSLATION_FAILED",
        source: str = "sign_to_speech",
        stage: str = "gloss_to_korean",
        status_code: int = 422,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )


class TextInputEmptyError(ServiceError):
    """정제된 텍스트 입력 문자열이 비어 있을 때 발생한다."""

    def __init__(
        self,
        message: str = "입력 텍스트가 비어 있습니다.",
        *,
        error_code: str = "TEXT_INPUT_EMPTY",
        source: str = "speech_to_sign",
        stage: str = "keypoint_pipeline",
        status_code: int = 400,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )


class GlossSequenceEmptyError(ServiceError):
    """평문을 gloss로 변환했지만 결과 시퀀스가 비어 있을 때 발생한다."""

    def __init__(
        self,
        message: str = "생성된 gloss 시퀀스가 없습니다.",
        *,
        error_code: str = "GLOSS_SEQUENCE_EMPTY",
        source: str = "speech_to_sign",
        stage: str = "korean_to_gloss",
        status_code: int = 422,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )


class GlossSequenceGenerationError(ServiceError):
    """CTC 추론 이후 gloss 시퀀스가 비어 있을 때 발생한다."""

    def __init__(
        self,
        message: str = "생성된 gloss 시퀀스가 없습니다.",
        *,
        error_code: str = "GLOSS_SEQUENCE_GENERATION_FAILED",
        source: str = "sign_to_speech",
        stage: str = "ctc_inference",
        status_code: int = 422,
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
            status_code=status_code,
        )
