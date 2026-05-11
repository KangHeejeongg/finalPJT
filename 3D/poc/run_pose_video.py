"""한글 인수 우회: 단어를 직접 하드코딩해서 실행"""
import sys
sys.argv = ['keypoint_to_pose_video.py', '--word', '왼쪽']

import keypoint_to_pose_video
import runpy
runpy.run_path('keypoint_to_pose_video.py', run_name='__main__')
