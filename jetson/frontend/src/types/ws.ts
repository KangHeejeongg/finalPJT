// * 공통 PayLoad

export type Role = 'hearing' | 'signer';

// ? 송신용 (signer_keypoints) - MediaPipe 출력 그대로
export type Landmark = {
    x: number;
    y: number;
    z: number;
    visibility: number;
};

// ? 수신용 keypoint frame point 타입 (visibility 없음)
// 현재 백엔드 응답은 keypoint_payload(자유 형식)로 변경되어 미사용. 향후 실제 keypoint frame 시퀀스 도입 시 재사용 예정.
export type Keypoint = {
    x: number;
    y: number;
    z: number;
}

// signer_keypoints 송신 시 1프레임 구조
export type SignerFrame = {
    poseLandmarks: Landmark[];
    leftHandLandmarks: Landmark[];
    rightHandLandmarks: Landmark[];
    faceLandmarks: Landmark[];
    videoWidth: number;
    videoHeight: number;
};

// keypoint frame 1프레임 구조
// 현재 백엔드 응답은 keypoint_payload(자유 형식)로 변경되어 미사용. 향후 실제 keypoint frame 시퀀스 도입 시 재사용 예정.
export type KeypointFrame = {
    frame_index: number;
    pose: Keypoint[];        // 33개 (MediaPipe Pose)
    left_hand: Keypoint[];   // 21개
    right_hand: Keypoint[];  // 21개
};

// sign_to_speech_result.audio
export type AudioPayload = {
    format: 'mp3';
    encoding: 'base64';
    content_type: 'audio/mpeg';
    byte_length: number;
    data: string; // base64로 인코딩된 mp3
};

// 청인이 받는 결과 payload (수어 -> 한국어/음성)
export type SignToSpeechResult = {
    source: 'signer';
    glosses: string[];
    korean: string;
    audio: AudioPayload;
};

// speech_to_sign_result.keypoint_payload
// 현재는 백엔드 더미가 signer_keypoints 형식(frames: SignerFrame[])을 그대로 재사용 중이며,
// 향후 실제 keypoint 사전 연결 시 형식이 바뀔 수 있어 일단 느슨하게 받는다.
export type KeypointPayload = Record<string, unknown>;

// speech_to_sign_result.timings — 단계별 소요 시간 (초)
export type SpeechToSignTimings = Record<string, number>;

// 농인이 받는 결과 페이로드 (한국어 -> 수어 keypoint payload)
export type SpeechToSignResult = {
    source: 'hearing';
    korean: string;
    glosses: string[];
    gloss_str: string;
    keypoint_url: string | null;
    keypoint_path: string | null;
    keypoint_payload: KeypointPayload;
    resolved_glosses: string[];
    missing_glosses: string[];
    coverage: number;
    timings: SpeechToSignTimings;
};

// * =================================
// * 공통 수신 메시지 (청인/농인 모두 받음)
// * =================================
export type ConnectedMessage = {
    type: 'connected';
    role: Role; // 나의 역할
};

export type PeerConnectedMessage = {
    type: 'peer_connected';
    role: Role; // 상대방 역할
};

export type PeerDisconnectedMessage = {
    type: 'peer_disconnected';
    role: Role; // 상대방 역할
};

export type PeerUnavailableMessage = {
    type: 'peer_unavailable';
    target: Role;
    message: string;
};

export type ProcessingPipeline = 'speech_to_sign' | 'sign_to_speech';

export type ProcessingMessage = {
    type: 'processing';
    pipeline: ProcessingPipeline;
};

export type ErrorMessage = {
    type: 'error';
    message: string;
}

export type PongMessage = {
    type: 'pong';
}

type CommonIncomingMessage =
| ConnectedMessage
| PeerConnectedMessage
| PeerDisconnectedMessage
| PeerUnavailableMessage
| ProcessingMessage
| ErrorMessage
| PongMessage;


// * =================================
// * 청인(hearing) 송신 / 수신
// * =================================
export type HearingTextMessage = {
    type: 'hearing_text';
    text: string;
};

export type AudioFormat = 'webm' | 'wav';

export type HearingAudioMessage = {
    type: 'hearing_audio';
    audio_base64: string;
    format: AudioFormat;
};

export type PingMessage = {
    type: 'ping';
};

export type HearingOutgoingMessage = 
| HearingTextMessage
| HearingAudioMessage
| PingMessage;

export type SignToSpeechResultMessage = {
    type: 'sign_to_speech_result';
} & SignToSpeechResult;

export type HearingIncomingMessage = 
| CommonIncomingMessage
| SignToSpeechResultMessage;

// * =================================
// * 농인(Signer) 송신 / 수신
// * =================================

export type SignerKeypointsMessage = {
    type: 'signer_keypoints';
    frames: SignerFrame[];
};

export type SignerOutgoingMessage = SignerKeypointsMessage | PingMessage;

export type SpeechToSignResultMessage = {
    type: 'speech_to_sign_result';
} & SpeechToSignResult;

export type SignerIncomingMessage = 
| CommonIncomingMessage
| SpeechToSignResultMessage;