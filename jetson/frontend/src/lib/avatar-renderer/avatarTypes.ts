import type { SignSentenceKeypointPayload, ViewerFrame, ViewerFramePeople } from '@/types/ws';

export type {
  SignSentenceKeypointPayload,
  ViewerFrame,
  ViewerFramePeople,
};

export type NormalizedAvatarPayload = {
  fps: number;
  frames: ViewerFrame[] | undefined;
};
