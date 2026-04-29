import React from 'react';
import { StyleSheet } from 'react-native';
import Svg, { Circle, Line } from 'react-native-svg';
import {
  KnownPoseLandmarkConnections,
  type FrameProcessInfo,
  type PoseLandmarkerResult,
  type ViewCoordinator,
} from 'react-native-mediapipe';

const JOINT_RADIUS = 5;
const STROKE_WIDTH = 2.5;

// Connection color by landmark indices
function connectionColor(a: number, b: number): string {
  const lo = Math.min(a, b);
  const hi = Math.max(a, b);
  if (hi <= 10) return '#EF9A9A';            // face
  if (lo >= 11 && hi <= 22) return '#4FC3F7'; // arms
  if (lo >= 23) return '#81C784';             // legs
  return '#FFD54F';                           // torso connectors
}

interface Props {
  result: PoseLandmarkerResult;
  viewCoordinator: ViewCoordinator;
  frameInfo: FrameProcessInfo;
  width: number;
  height: number;
}

export function PoseOverlay({ result, viewCoordinator, frameInfo, width, height }: Props) {
  const frameDims = viewCoordinator.getFrameDims(frameInfo);

  const allPoses = result.landmarks.map((pose) =>
    pose.map((lm) => viewCoordinator.convertPoint(frameDims, lm))
  );

  return (
    <Svg width={width} height={height} style={StyleSheet.absoluteFill} pointerEvents="none">
      {allPoses.map((landmarks, poseIdx) => (
        <React.Fragment key={poseIdx}>
          {KnownPoseLandmarkConnections.map(([a, b], connIdx) => {
            const pa = landmarks[a];
            const pb = landmarks[b];
            if (!pa || !pb) return null;
            return (
              <Line
                key={connIdx}
                x1={pa.x}
                y1={pa.y}
                x2={pb.x}
                y2={pb.y}
                stroke={connectionColor(a, b)}
                strokeWidth={STROKE_WIDTH}
                strokeLinecap="round"
                opacity={0.9}
              />
            );
          })}
          {landmarks.map((pt, lmIdx) => (
            <Circle
              key={lmIdx}
              cx={pt.x}
              cy={pt.y}
              r={JOINT_RADIUS}
              fill="white"
              stroke="rgba(0,0,0,0.4)"
              strokeWidth={1}
            />
          ))}
        </React.Fragment>
      ))}
    </Svg>
  );
}
