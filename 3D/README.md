# 3D Test

Three.js + Vite based GLB avatar test environment.

## Run

```bash
npm.cmd install
npm.cmd run dev
```

## Included

- `public/models/model.glb`: Avaturn T2 sample avatar
- `public/videos/sample.mp4`: reference sign video
- `public/data/`: slot for future keypoint JSON files
- GLB loading and camera controls
- Bone and blendshape debug panel
- Manual pose and blendshape test controls

## Docs

- `docs/interpolation-module-design.md`: Jetson Nano oriented interpolation module design for clip stitching before avatar retargeting

## Next Steps

1. Place keypoint JSON sequences under `public/data`
2. Add pose and hand to bone mapping
3. Add face to blendshape mapping
4. Sync reference video playback with avatar playback
