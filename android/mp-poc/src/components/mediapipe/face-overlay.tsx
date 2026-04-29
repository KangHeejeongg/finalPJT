import React from 'react';
import { StyleSheet } from 'react-native';
import Svg, { Circle, Polyline } from 'react-native-svg';
import type { Dims, FaceLandmarkerResult } from 'react-native-mediapipe';

// MediaPipe Face Mesh contour landmark indices
const FACE_OVAL = [10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109,10];
const LEFT_EYE  = [33,7,163,144,145,153,154,155,133,173,157,158,159,160,161,246,33];
const RIGHT_EYE = [362,382,381,380,374,373,390,249,263,466,388,387,386,385,384,398,362];
const LEFT_BROW = [70,63,105,66,107,55,65,52,53,46];
const RIGHT_BROW= [300,293,334,296,336,285,295,282,283,276];
const LIPS_OUT  = [61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146,61];
const LIPS_IN   = [78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95,78];
const LEFT_IRIS = [468,469,470,471,472,468];
const RIGHT_IRIS= [473,474,475,476,477,473];

interface ContourGroup {
  indices: number[];
  color: string;
  width: number;
}

const CONTOURS: ContourGroup[] = [
  { indices: FACE_OVAL,  color: '#80DEEA', width: 1.5 },
  { indices: LEFT_EYE,   color: '#A5D6A7', width: 1.5 },
  { indices: RIGHT_EYE,  color: '#A5D6A7', width: 1.5 },
  { indices: LEFT_BROW,  color: '#FFF59D', width: 1.5 },
  { indices: RIGHT_BROW, color: '#FFF59D', width: 1.5 },
  { indices: LIPS_OUT,   color: '#F48FB1', width: 2 },
  { indices: LIPS_IN,    color: '#F48FB1', width: 1.5 },
  { indices: LEFT_IRIS,  color: '#90CAF9', width: 2 },
  { indices: RIGHT_IRIS, color: '#90CAF9', width: 2 },
];

// Highlight landmark indices with dots
const KEY_DOTS = [1, 4, 6, 9, 10, 152, 33, 263, 61, 291];

interface Props {
  result: FaceLandmarkerResult;
  viewSize: Dims;
  mirrored: boolean;
  frameWidth: number;
  frameHeight: number;
  width: number;
  height: number;
}

export function FaceOverlay({ result, viewSize, mirrored, frameWidth, frameHeight, width, height }: Props) {
  // Cover-mode coordinate transform: frame normalized → view pixels
  const frameAspect = frameWidth / frameHeight;
  const viewAspect  = viewSize.width / viewSize.height;

  let scale: number, offsetX: number, offsetY: number;
  if (frameAspect > viewAspect) {
    scale   = viewSize.height / frameHeight;
    offsetX = -(frameWidth * scale - viewSize.width) / 2;
    offsetY = 0;
  } else {
    scale   = viewSize.width / frameWidth;
    offsetX = 0;
    offsetY = -(frameHeight * scale - viewSize.height) / 2;
  }

  const toX = (nx: number) => {
    const fx = mirrored ? (1 - nx) * frameWidth : nx * frameWidth;
    return fx * scale + offsetX;
  };
  const toY = (ny: number) => ny * frameHeight * scale + offsetY;

  return (
    <Svg width={width} height={height} style={StyleSheet.absoluteFill} pointerEvents="none">
      {result.faceLandmarks.map((landmarks, faceIdx) => (
        <React.Fragment key={faceIdx}>
          {CONTOURS.map(({ indices, color, width: strokeWidth }, groupIdx) => {
            const pts = indices
              .map((i) => {
                const lm = landmarks[i];
                if (!lm) return null;
                return `${toX(lm.x)},${toY(lm.y)}`;
              })
              .filter(Boolean)
              .join(' ');
            if (!pts) return null;
            return (
              <Polyline
                key={groupIdx}
                points={pts}
                fill="none"
                stroke={color}
                strokeWidth={strokeWidth}
                strokeLinecap="round"
                strokeLinejoin="round"
                opacity={0.9}
              />
            );
          })}
          {KEY_DOTS.map((i) => {
            const lm = landmarks[i];
            if (!lm) return null;
            return (
              <Circle
                key={i}
                cx={toX(lm.x)}
                cy={toY(lm.y)}
                r={3}
                fill="white"
                opacity={0.8}
              />
            );
          })}
        </React.Fragment>
      ))}
    </Svg>
  );
}
