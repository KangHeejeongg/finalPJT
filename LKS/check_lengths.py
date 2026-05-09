import numpy as np
from pathlib import Path

cache = Path('data/derived/cache')
npys = [p for p in cache.glob('*.npy') if not p.stem.startswith('mal_')][:5000]

lengths = [np.load(p, mmap_mode='r').shape[0] for p in npys]
lengths.sort()
n = len(lengths)
print(f'샘플 수: {n}')
print(f'평균: {np.mean(lengths):.0f}  중앙값: {np.median(lengths):.0f}  최대: {max(lengths)}')
print(f'90%ile: {lengths[int(n*0.9)]}  95%ile: {lengths[int(n*0.95)]}  99%ile: {lengths[int(n*0.99)]}')
print(f'256프레임 초과: {sum(1 for l in lengths if l > 256)} ({sum(1 for l in lengths if l > 256)/n*100:.1f}%)')
print(f'512프레임 초과: {sum(1 for l in lengths if l > 512)} ({sum(1 for l in lengths if l > 512)/n*100:.1f}%)')
