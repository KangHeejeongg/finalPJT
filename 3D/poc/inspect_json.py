import json
with open(r'c:\SSAFY\E104\S14P31E104\3D\data\words\왼쪽.json', encoding='utf-8') as f:
    d = json.load(f)
sample = d['sample']
kps = sample['keypoints']['image_2d']
print('image_2d keys:', list(kps.keys()))
for k, v in kps.items():
    print(f'  {k}: shape={v["shape"]}')
print('fps:', sample['segment']['fps'])
print('frame_count:', sample['segment']['frame_count'])
