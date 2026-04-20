"""
AI Hub 한국수어 데이터셋 — Keypoint 시각화 도구
==================================================
수어 영상(.mp4) 위에 keypoint JSON 좌표를 오버레이하여 시각화합니다.

사용법:
    python visualize_keypoints.py --video <영상경로> --keypoint <keypoint_json경로> --morpheme <morpheme_json경로>

예시:
    python visualize_keypoints.py \
        --video ./data/WORD_0001_F_01.mp4 \
        --keypoint ./data/WORD_0001_F_01.json \
        --morpheme ./data/WORD_0001_morpheme.json \
        --output ./output/result.mp4

옵션:
    --video       수어 영상 파일 경로 (.mp4)
    --keypoint    키포인트 JSON 파일 경로
    --morpheme    형태소/비수지 JSON 파일 경로 (선택)
    --output      결과 영상 저장 경로 (선택, 없으면 실시간 재생)
    --show-face   얼굴 키포인트 표시 여부 (기본: True)
    --show-pose   포즈 키포인트 표시 여부 (기본: True)
    --show-hands  손 키포인트 표시 여부 (기본: True)
"""

import json
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np


# ============================================================
# 색상 정의 (BGR)
# ============================================================
COLOR_POSE = (0, 255, 0)       # 초록 — 포즈 (몸체)
COLOR_LEFT_HAND = (255, 0, 0)  # 파랑 — 왼손
COLOR_RIGHT_HAND = (0, 0, 255) # 빨강 — 오른손
COLOR_FACE = (0, 255, 255)     # 노랑 — 얼굴
COLOR_TEXT_BG = (0, 0, 0)      # 텍스트 배경
COLOR_TEXT = (255, 255, 255)   # 텍스트

# 키포인트 연결선 (뼈대)
# OpenPose 25 body keypoints 기준
POSE_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),      # 오른팔
    (1, 5), (5, 6), (6, 7),              # 왼팔
    (0, 15), (15, 17), (0, 16), (16, 18), # 얼굴 윤곽
    (1, 8),                               # 몸통
    (8, 9), (9, 10), (10, 11),           # 오른다리
    (8, 12), (12, 13), (13, 14),         # 왼다리
]

# MediaPipe Hand 21 keypoints 연결선
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),       # 엄지
    (0, 5), (5, 6), (6, 7), (7, 8),       # 검지
    (0, 9), (9, 10), (10, 11), (11, 12),  # 중지
    (0, 13), (13, 14), (14, 15), (15, 16),# 약지
    (0, 17), (17, 18), (18, 19), (19, 20),# 소지
    (5, 9), (9, 13), (13, 17),            # 손바닥 가로
]


# ============================================================
# 키포인트 JSON 파싱
# ============================================================
def parse_keypoint_json(json_path: str) -> dict:
    """
    AI Hub keypoint JSON을 파싱합니다.
    
    JSON 구조 (추정 — AI Hub 데이터 기준):
    각 프레임별로 다음 키포인트가 저장됨:
    - pose_keypoints_2d: 25개 × (x, y, confidence) = 75개 값
    - hand_left_keypoints_2d: 21개 × (x, y, confidence) = 63개 값
    - hand_right_keypoints_2d: 21개 × (x, y, confidence) = 63개 값
    - face_keypoints_2d: 70개 × (x, y, confidence) = 210개 값
    """
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data


def extract_keypoints_from_frame(frame_data: dict) -> dict:
    """
    프레임 데이터에서 각 부위별 키포인트를 (x, y, confidence) 튜플 리스트로 변환합니다.
    
    AI Hub 데이터 형식에 맞게 키 이름을 자동 감지합니다.
    """
    result = {
        'pose': [],
        'left_hand': [],
        'right_hand': [],
        'face': [],
    }
    
    # 키 이름 매핑 (AI Hub 데이터에서 사용할 수 있는 다양한 키 이름)
    key_mappings = {
        'pose': ['pose_keypoints_2d', 'pose', 'body_keypoints_2d', 'body'],
        'left_hand': ['hand_left_keypoints_2d', 'left_hand', 'hand_left'],
        'right_hand': ['hand_right_keypoints_2d', 'right_hand', 'hand_right'],
        'face': ['face_keypoints_2d', 'face', 'facial_keypoints_2d'],
    }
    
    for part, possible_keys in key_mappings.items():
        raw_values = None
        for key in possible_keys:
            if key in frame_data:
                raw_values = frame_data[key]
                break
        
        if raw_values is None:
            continue
        
        # flat 배열을 (x, y, confidence) 튜플로 변환
        if isinstance(raw_values, list):
            points = []
            for i in range(0, len(raw_values), 3):
                if i + 2 < len(raw_values):
                    x = float(raw_values[i])
                    y = float(raw_values[i + 1])
                    conf = float(raw_values[i + 2])
                    points.append((x, y, conf))
            result[part] = points
    
    return result


# ============================================================
# 형태소/비수지 JSON 파싱
# ============================================================
def parse_morpheme_json(json_path: str) -> list:
    """
    형태소/비수지 JSON을 파싱합니다.
    
    JSON 구조 (AI Hub 기준):
    {
        "0": {
            "metaData": {
                "url": "...",
                "data": [
                    {"start": "1.694", "end": "2.020", "attributes": [{"name": "화장실"}]},
                    {"start": "2.027", "end": "3.648", "attributes": [{"name": "있다", "attribute": ["의문사없는 의문형"]}]}
                ]
            }
        }
    }
    """
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    segments = []
    
    # 다양한 JSON 구조에 대응
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, dict) and 'metaData' in value:
                meta = value['metaData']
                if isinstance(meta, dict):
                    # data 키 또는 리스트 내부 탐색
                    data_list = None
                    if isinstance(meta, list):
                        data_list = meta
                    elif 'data' in meta:
                        data_list = meta['data'] if isinstance(meta['data'], list) else [meta['data']]
                    else:
                        # meta 자체가 리스트 형태로 저장된 경우
                        for mk, mv in meta.items():
                            if isinstance(mv, list):
                                data_list = mv
                                break
                    
                    if data_list:
                        for item in data_list:
                            if isinstance(item, dict) and 'start' in item and 'end' in item:
                                seg = {
                                    'start': float(item['start']),
                                    'end': float(item['end']),
                                    'name': '',
                                    'attributes': []
                                }
                                attrs = item.get('attributes', [])
                                if isinstance(attrs, list):
                                    for attr in attrs:
                                        if isinstance(attr, dict):
                                            if 'name' in attr:
                                                seg['name'] = attr['name']
                                            if 'attribute' in attr:
                                                seg['attributes'] = attr['attribute']
                                segments.append(seg)
    
    return segments


# ============================================================
# 시각화
# ============================================================
def draw_keypoints(frame: np.ndarray, keypoints: dict, 
                   show_pose=True, show_hands=True, show_face=True,
                   confidence_threshold=0.3) -> np.ndarray:
    """프레임 위에 키포인트를 그립니다."""
    
    overlay = frame.copy()
    h, w = frame.shape[:2]
    
    def draw_points_and_connections(points, connections, color, point_radius=3, line_thickness=1):
        """키포인트와 연결선을 그립니다."""
        if not points:
            return
        
        # 연결선 먼저 그리기
        for (i, j) in connections:
            if i < len(points) and j < len(points):
                x1, y1, c1 = points[i]
                x2, y2, c2 = points[j]
                if c1 > confidence_threshold and c2 > confidence_threshold:
                    # 좌표가 정규화되어 있으면 실제 픽셀로 변환
                    if x1 <= 1.0 and y1 <= 1.0:
                        pt1 = (int(x1 * w), int(y1 * h))
                        pt2 = (int(x2 * w), int(y2 * h))
                    else:
                        pt1 = (int(x1), int(y1))
                        pt2 = (int(x2), int(y2))
                    cv2.line(overlay, pt1, pt2, color, line_thickness, cv2.LINE_AA)
        
        # 키포인트 점 그리기
        for (x, y, conf) in points:
            if conf > confidence_threshold:
                if x <= 1.0 and y <= 1.0:
                    pt = (int(x * w), int(y * h))
                else:
                    pt = (int(x), int(y))
                cv2.circle(overlay, pt, point_radius, color, -1, cv2.LINE_AA)
    
    # 포즈 (몸체)
    if show_pose and keypoints['pose']:
        draw_points_and_connections(
            keypoints['pose'], POSE_CONNECTIONS, COLOR_POSE,
            point_radius=4, line_thickness=2
        )
    
    # 왼손
    if show_hands and keypoints['left_hand']:
        draw_points_and_connections(
            keypoints['left_hand'], HAND_CONNECTIONS, COLOR_LEFT_HAND,
            point_radius=2, line_thickness=1
        )
    
    # 오른손
    if show_hands and keypoints['right_hand']:
        draw_points_and_connections(
            keypoints['right_hand'], HAND_CONNECTIONS, COLOR_RIGHT_HAND,
            point_radius=2, line_thickness=1
        )
    
    # 얼굴 (점만 그림 — 연결선은 복잡하므로 생략)
    if show_face and keypoints['face']:
        for (x, y, conf) in keypoints['face']:
            if conf > confidence_threshold:
                if x <= 1.0 and y <= 1.0:
                    pt = (int(x * w), int(y * h))
                else:
                    pt = (int(x), int(y))
                cv2.circle(overlay, pt, 1, COLOR_FACE, -1, cv2.LINE_AA)
    
    # 원본과 오버레이를 살짝 블렌딩 (키포인트가 자연스럽게 보이도록)
    result = cv2.addWeighted(overlay, 0.85, frame, 0.15, 0)
    return result


def draw_morpheme_info(frame: np.ndarray, segments: list, current_time: float) -> np.ndarray:
    """현재 시간에 해당하는 형태소/비수지 정보를 프레임 하단에 표시합니다."""
    
    h, w = frame.shape[:2]
    current_morpheme = None
    
    for seg in segments:
        if seg['start'] <= current_time <= seg['end']:
            current_morpheme = seg
            break
    
    if current_morpheme:
        name = current_morpheme['name']
        attrs = current_morpheme.get('attributes', [])
        
        # 형태소 이름
        text = f"[{name}]"
        if attrs:
            text += f"  ({', '.join(attrs)})"
        
        # 텍스트 배경
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.8
        thickness = 2
        (text_w, text_h), _ = cv2.getTextSize(text, font, font_scale, thickness)
        
        # 한글 렌더링은 cv2 기본으로 안 되므로, PIL 사용 가능 여부 체크
        try:
            from PIL import ImageFont, ImageDraw, Image
            
            pil_img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            draw = ImageDraw.Draw(pil_img)
            
            # 한글 폰트 시도
            font_paths = [
                '/usr/share/fonts/truetype/nanum/NanumGothic.ttf',
                '/usr/share/fonts/truetype/noto/NotoSansKR-Regular.otf',
                '/System/Library/Fonts/AppleSDGothicNeo.ttc',
                'C:/Windows/Fonts/malgun.ttf',
            ]
            pil_font = None
            for fp in font_paths:
                try:
                    pil_font = ImageFont.truetype(fp, 24)
                    break
                except:
                    continue
            
            if pil_font is None:
                pil_font = ImageFont.load_default()
            
            bbox = draw.textbbox((0, 0), text, font=pil_font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            
            # 하단 중앙에 배경 + 텍스트
            x = (w - tw) // 2
            y = h - 60
            draw.rectangle([x - 10, y - 5, x + tw + 10, y + th + 5], fill=(0, 0, 0, 180))
            draw.text((x, y), text, font=pil_font, fill=(255, 255, 255))
            
            frame = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        
        except ImportError:
            # PIL 없으면 영문으로 대체 표시
            y = h - 40
            x = (w - text_w) // 2
            cv2.rectangle(frame, (x - 10, y - text_h - 10), (x + text_w + 10, y + 10), COLOR_TEXT_BG, -1)
            cv2.putText(frame, text, (x, y), font, font_scale, COLOR_TEXT, thickness, cv2.LINE_AA)
    
    return frame


def draw_confidence_stats(frame: np.ndarray, keypoints: dict) -> np.ndarray:
    """우측 상단에 confidence 통계를 표시합니다."""
    
    h, w = frame.shape[:2]
    stats = []
    
    for part_name, color in [('pose', COLOR_POSE), ('left_hand', COLOR_LEFT_HAND), 
                              ('right_hand', COLOR_RIGHT_HAND), ('face', COLOR_FACE)]:
        points = keypoints.get(part_name, [])
        if points:
            confs = [c for (_, _, c) in points if c > 0]
            if confs:
                avg_conf = np.mean(confs)
                high_conf_ratio = len([c for c in confs if c > 0.5]) / len(confs)
                stats.append((part_name, avg_conf, high_conf_ratio, color))
    
    font = cv2.FONT_HERSHEY_SIMPLEX
    y_offset = 30
    
    for (name, avg, ratio, color) in stats:
        label_map = {'pose': 'Pose', 'left_hand': 'L-Hand', 'right_hand': 'R-Hand', 'face': 'Face'}
        text = f"{label_map.get(name, name)}: {avg:.2f} ({ratio*100:.0f}%)"
        cv2.putText(frame, text, (w - 250, y_offset), font, 0.5, color, 1, cv2.LINE_AA)
        y_offset += 22
    
    return frame


def draw_legend(frame: np.ndarray) -> np.ndarray:
    """좌측 상단에 범례를 표시합니다."""
    
    items = [
        ("Pose", COLOR_POSE),
        ("L-Hand", COLOR_LEFT_HAND),
        ("R-Hand", COLOR_RIGHT_HAND),
        ("Face", COLOR_FACE),
    ]
    
    font = cv2.FONT_HERSHEY_SIMPLEX
    y = 25
    for (label, color) in items:
        cv2.circle(frame, (20, y), 5, color, -1)
        cv2.putText(frame, label, (32, y + 5), font, 0.45, color, 1, cv2.LINE_AA)
        y += 22
    
    return frame


# ============================================================
# 메인 시각화 루프
# ============================================================
def visualize(video_path: str, keypoint_path: str, morpheme_path: str = None,
              output_path: str = None, show_face=True, show_pose=True, show_hands=True):
    """영상 위에 키포인트를 오버레이하여 시각화합니다."""
    
    # 영상 열기
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"[에러] 영상을 열 수 없습니다: {video_path}")
        sys.exit(1)
    
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    
    print(f"[정보] 영상: {width}x{height}, {fps}fps, {total_frames}프레임")
    
    # 키포인트 JSON 로드
    kp_data = parse_keypoint_json(keypoint_path)
    print(f"[정보] 키포인트 JSON 로드 완료")
    
    # 키포인트 데이터에서 프레임별 데이터 추출
    # AI Hub JSON 구조에 따라 적응적으로 파싱
    frame_keypoints = {}
    
    if isinstance(kp_data, dict):
        # 구조 1: {"0": {...}, "1": {...}, ...} — 프레임 인덱스가 키
        if all(k.isdigit() for k in list(kp_data.keys())[:5]):
            for frame_idx_str, frame_data in kp_data.items():
                frame_keypoints[int(frame_idx_str)] = frame_data
        
        # 구조 2: {"frames": [{...}, {...}, ...]} 또는 {"data": [...]}
        elif 'frames' in kp_data:
            for i, fd in enumerate(kp_data['frames']):
                frame_keypoints[i] = fd
        elif 'data' in kp_data and isinstance(kp_data['data'], list):
            for i, fd in enumerate(kp_data['data']):
                frame_keypoints[i] = fd
        
        # 구조 3: 키포인트가 한 레벨 더 깊이 있는 경우
        else:
            for key, value in kp_data.items():
                if isinstance(value, dict):
                    # people 키 아래에 있을 수 있음 (OpenPose 형식)
                    if 'people' in value and isinstance(value['people'], list):
                        if value['people']:
                            frame_keypoints[int(key) if key.isdigit() else 0] = value['people'][0]
                    else:
                        if key.isdigit():
                            frame_keypoints[int(key)] = value
    
    elif isinstance(kp_data, list):
        # 구조 4: [{...}, {...}, ...] — 프레임 리스트
        for i, fd in enumerate(kp_data):
            frame_keypoints[i] = fd
    
    print(f"[정보] 파싱된 프레임 수: {len(frame_keypoints)}")
    
    # 형태소 데이터 로드 (선택)
    morpheme_segments = []
    if morpheme_path:
        morpheme_segments = parse_morpheme_json(morpheme_path)
        print(f"[정보] 형태소 세그먼트 {len(morpheme_segments)}개 로드")
    
    # 출력 영상 설정
    writer = None
    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        writer = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    
    # confidence 통계 수집
    all_confidences = {'pose': [], 'left_hand': [], 'right_hand': [], 'face': []}
    
    frame_idx = 0
    print(f"\n[시작] 시각화 진행 중... (ESC로 종료)\n")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        current_time = frame_idx / fps
        
        # 해당 프레임의 키포인트 가져오기
        if frame_idx in frame_keypoints:
            kp = extract_keypoints_from_frame(frame_keypoints[frame_idx])
        else:
            kp = {'pose': [], 'left_hand': [], 'right_hand': [], 'face': []}
        
        # confidence 통계 수집
        for part in all_confidences:
            for (_, _, c) in kp.get(part, []):
                if c > 0:
                    all_confidences[part].append(c)
        
        # 키포인트 오버레이
        frame = draw_keypoints(frame, kp, show_pose=show_pose, 
                               show_hands=show_hands, show_face=show_face)
        
        # 범례
        frame = draw_legend(frame)
        
        # confidence 통계
        frame = draw_confidence_stats(frame, kp)
        
        # 형태소 정보
        if morpheme_segments:
            frame = draw_morpheme_info(frame, morpheme_segments, current_time)
        
        # 프레임 번호 / 시간 표시
        time_text = f"Frame: {frame_idx}/{total_frames}  Time: {current_time:.2f}s"
        cv2.putText(frame, time_text, (10, height - 15), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1, cv2.LINE_AA)
        
        # 출력
        if writer:
            writer.write(frame)
        else:
            cv2.imshow('KSL Keypoint Visualizer', frame)
            key = cv2.waitKey(int(1000 / fps))
            if key == 27:  # ESC
                break
            elif key == ord(' '):  # 스페이스바 — 일시정지
                cv2.waitKey(0)
        
        frame_idx += 1
        
        # 진행 표시
        if frame_idx % 100 == 0:
            print(f"  처리 중... {frame_idx}/{total_frames} ({frame_idx/total_frames*100:.1f}%)")
    
    # 정리
    cap.release()
    if writer:
        writer.release()
        print(f"\n[완료] 결과 영상 저장: {output_path}")
    else:
        cv2.destroyAllWindows()
    
    # 전체 confidence 통계 출력
    print(f"\n{'='*50}")
    print(f"Confidence 통계 요약")
    print(f"{'='*50}")
    for part, confs in all_confidences.items():
        if confs:
            avg = np.mean(confs)
            high_ratio = len([c for c in confs if c > 0.5]) / len(confs) * 100
            print(f"  {part:>12s}: 평균 {avg:.3f} | 0.5 이상 비율 {high_ratio:.1f}% | 총 {len(confs)}개")
        else:
            print(f"  {part:>12s}: 데이터 없음")
    print(f"{'='*50}")
    
    # PoC-A1 통과 기준 판단
    total_points = sum(len(v) for v in all_confidences.values())
    high_conf_points = sum(1 for v in all_confidences.values() for c in v if c > 0.5)
    if total_points > 0:
        overall_ratio = high_conf_points / total_points * 100
        print(f"\n  전체 confidence 0.5↑ 비율: {overall_ratio:.1f}%")
        if overall_ratio >= 85:
            print(f"  ✅ PoC-A1 통과 기준 충족 (85% 이상)")
        else:
            print(f"  ❌ PoC-A1 통과 기준 미달 (85% 미만)")


# ============================================================
# 진입점
# ============================================================
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='AI Hub 한국수어 Keypoint 시각화 도구')
    parser.add_argument('--video', required=True, help='수어 영상 파일 경로 (.mp4)')
    parser.add_argument('--keypoint', required=True, help='키포인트 JSON 파일 경로')
    parser.add_argument('--morpheme', default=None, help='형태소/비수지 JSON 파일 경로 (선택)')
    parser.add_argument('--output', default=None, help='결과 영상 저장 경로 (없으면 실시간 재생)')
    parser.add_argument('--show-face', default=True, type=lambda x: x.lower() == 'true')
    parser.add_argument('--show-pose', default=True, type=lambda x: x.lower() == 'true')
    parser.add_argument('--show-hands', default=True, type=lambda x: x.lower() == 'true')
    
    args = parser.parse_args()
    
    # 파일 존재 확인
    if not Path(args.video).exists():
        print(f"[에러] 영상 파일을 찾을 수 없습니다: {args.video}")
        sys.exit(1)
    if not Path(args.keypoint).exists():
        print(f"[에러] 키포인트 JSON 파일을 찾을 수 없습니다: {args.keypoint}")
        sys.exit(1)
    if args.morpheme and not Path(args.morpheme).exists():
        print(f"[경고] 형태소 JSON 파일을 찾을 수 없습니다: {args.morpheme}")
        args.morpheme = None
    
    visualize(
        video_path=args.video,
        keypoint_path=args.keypoint,
        morpheme_path=args.morpheme,
        output_path=args.output,
        show_face=args.show_face,
        show_pose=args.show_pose,
        show_hands=args.show_hands,
    )