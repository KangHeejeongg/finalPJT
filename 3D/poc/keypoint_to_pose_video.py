"""
POC Step 1: word JSON keypoints -> OpenPose-style skeleton video

Usage:
    python keypoint_to_pose_video.py --word 왼쪽
    python keypoint_to_pose_video.py --word 왼쪽 --size 512 --output-dir ./output
"""

import argparse
import json
import numpy as np
import cv2
from pathlib import Path

# Body-25 limb pairs (OpenPose format used in AIHub)
BODY25_PAIRS = [
    (1, 8), (1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
    (8, 9), (9, 10), (10, 11), (8, 12), (12, 13), (13, 14),
    (1, 0), (0, 15), (15, 17), (0, 16), (16, 18),
    (14, 19), (19, 20), (14, 21),
    (11, 22), (22, 23), (11, 24),
]

BODY25_COLORS = [
    (255, 0, 85), (255, 0, 0), (255, 85, 0), (255, 170, 0),
    (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0),
    (0, 255, 85), (0, 255, 170), (0, 255, 255), (0, 170, 255),
    (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255),
    (255, 0, 255), (255, 0, 170), (255, 0, 85), (255, 0, 0),
    (255, 85, 0), (170, 85, 0), (85, 85, 0), (0, 85, 85),
]

HAND_PAIRS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (0, 9), (9, 10), (10, 11), (11, 12),
    (0, 13), (13, 14), (14, 15), (15, 16),
    (0, 17), (17, 18), (18, 19), (19, 20),
]

HAND_FINGER_COLORS = [
    (255, 50, 50), (255, 150, 50), (255, 255, 50), (50, 255, 50), (50, 150, 255),
]


def compute_crop(pose_frames, src_w=1920, src_h=1080, margin=0.15):
    """상체 중심으로 자동 crop 영역 계산 (어깨~머리 기준)"""
    all_x, all_y = [], []
    for pose in pose_frames:
        pts = np.array(pose)
        # 상체 keypoints: 0(코), 1(목), 2(우어깨), 5(좌어깨), 15,16(눈), 17,18(귀)
        upper = pts[[0, 1, 2, 3, 4, 5, 6, 7, 15, 16, 17, 18]]
        visible = upper[upper[:, 2] > 0.1]
        if len(visible):
            all_x.extend(visible[:, 0].tolist())
            all_y.extend(visible[:, 1].tolist())

    if not all_x:
        return 0, 0, src_w, src_h

    cx = (min(all_x) + max(all_x)) / 2
    cy = (min(all_y) + max(all_y)) / 2

    # 어깨 너비 기반으로 crop 크기 결정
    shoulder_w = max(all_x) - min(all_x)
    crop_size = max(shoulder_w * 3.0, src_h * 0.7)

    x1 = int(cx - crop_size / 2)
    y1 = int(cy - crop_size * 0.35)
    x2 = int(cx + crop_size / 2)
    y2 = int(y1 + crop_size)

    # clamp
    x1 = max(0, x1)
    y1 = max(0, y1)
    x2 = min(src_w, x2)
    y2 = min(src_h, y2)
    return x1, y1, x2, y2


def draw_skeleton(frame_data, out_w, out_h, crop, conf_thresh=0.05):
    x1, y1, x2, y2 = crop
    crop_w = x2 - x1
    crop_h = y2 - y1
    scale_x = out_w / crop_w
    scale_y = out_h / crop_h

    canvas = np.zeros((out_h, out_w, 3), dtype=np.uint8)

    def to_canvas(pts):
        result = np.array(pts, dtype=np.float32)
        result[:, 0] = (result[:, 0] - x1) * scale_x
        result[:, 1] = (result[:, 1] - y1) * scale_y
        return result

    def pt(arr, i):
        return (int(arr[i, 0]), int(arr[i, 1]))

    # Body
    pose = to_canvas(frame_data['pose'])
    for i, (a, b) in enumerate(BODY25_PAIRS):
        if pose[a, 2] > conf_thresh and pose[b, 2] > conf_thresh:
            color = BODY25_COLORS[i % len(BODY25_COLORS)]
            cv2.line(canvas, pt(pose, a), pt(pose, b), color, 3, cv2.LINE_AA)
    for p in pose:
        if p[2] > conf_thresh:
            cv2.circle(canvas, (int(p[0]), int(p[1])), 4, (255, 255, 255), -1, cv2.LINE_AA)

    # Hands
    for hand_key, base_color in [('left_hand', (0, 220, 80)), ('right_hand', (220, 80, 0))]:
        hand = to_canvas(frame_data[hand_key])
        for finger_idx, (start, end) in enumerate([
            (0, 5), (5, 9), (9, 13), (13, 17), (17, 21)
        ]):
            color = HAND_FINGER_COLORS[finger_idx]
            for j in range(start, end):
                a, b = HAND_PAIRS[j - 1 if j > 0 else 0]
            for a, b in HAND_PAIRS:
                if hand[a, 2] > conf_thresh and hand[b, 2] > conf_thresh:
                    cv2.line(canvas, pt(hand, a), pt(hand, b), base_color, 2, cv2.LINE_AA)
        for p in hand:
            if p[2] > conf_thresh:
                cv2.circle(canvas, (int(p[0]), int(p[1])), 3, (255, 220, 50), -1, cv2.LINE_AA)

    # Face (contour only: 첫 17 point가 얼굴 윤곽)
    face = to_canvas(frame_data['face'])
    for i in range(16):
        if face[i, 2] > conf_thresh and face[i + 1, 2] > conf_thresh:
            cv2.line(canvas, pt(face, i), pt(face, i + 1), (160, 160, 160), 1, cv2.LINE_AA)
    for p in face:
        if p[2] > conf_thresh:
            cv2.circle(canvas, (int(p[0]), int(p[1])), 1, (180, 180, 180), -1)

    return canvas


def load_word(word_json_path):
    with open(word_json_path, encoding='utf-8') as f:
        d = json.load(f)
    sample = d['sample']
    kps = sample['keypoints']['image_2d']
    frames = [
        {
            'pose': kps['pose']['values'][i],
            'face': kps['face']['values'][i],
            'left_hand': kps['left_hand']['values'][i],
            'right_hand': kps['right_hand']['values'][i],
        }
        for i in range(sample['segment']['frame_count'])
    ]
    fps = sample['segment']['fps']
    return frames, fps


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--word', required=True, help='단어 (예: 왼쪽)')
    parser.add_argument('--words-dir', default=r'c:\SSAFY\E104\S14P31E104\3D\data\words')
    parser.add_argument('--output-dir', default=r'c:\SSAFY\E104\S14P31E104\3D\poc\output')
    parser.add_argument('--size', type=int, default=512, help='출력 영상 크기 (정사각형)')
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    word_path = Path(args.words_dir) / f'{args.word}.json'
    if not word_path.exists():
        print(f'ERROR: {word_path} 없음')
        return

    frames, fps = load_word(word_path)
    print(f'{args.word}: {len(frames)} frames @ {fps}fps')

    crop = compute_crop([f['pose'] for f in frames])
    print(f'crop: {crop}')

    out_path = out_dir / f'pose_{args.word}.mp4'
    writer = cv2.VideoWriter(
        str(out_path),
        cv2.VideoWriter_fourcc(*'mp4v'),
        fps,
        (args.size, args.size),
    )

    for frame in frames:
        img = draw_skeleton(frame, args.size, args.size, crop)
        writer.write(img)

    writer.release()
    print(f'Saved -> {out_path}')


if __name__ == '__main__':
    main()
