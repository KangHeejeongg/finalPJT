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
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.source = source
        self.stage = stage


class GlossInputEmptyError(ServiceError):
    """정제된 gloss 입력 문자열이 비어 있을 때 발생한다."""

    def __init__(
        self,
        message: str = "gloss 입력이 비어 있습니다.",
        *,
        error_code: str = "GLOSS_INPUT_EMPTY",
        source: str = "sign_to_speech",
        stage: str = "gloss_to_speech",
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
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
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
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
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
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
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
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
    ) -> None:
        super().__init__(
            message,
            error_code=error_code,
            source=source,
            stage=stage,
        )
