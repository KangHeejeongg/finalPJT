# 3D Data Inventory

Created: 2026-04-23

This folder was copied from:

```text
D:\ssafy\3_자율\3D_test
```

to:

```text
D:\ssafy\3_자율\S14P31E104\3D
```

The copied 3D project included frontend source code, build/dependency folders, browser-served static assets, frame-level keypoint data, source videos, and generated analysis datasets.

## Data Folders Found

| Path | Files | Size | Description |
|---|---:|---:|---|
| `public/data` | 179,257 | 1.852 GB | Browser-served JSON data used by the 3D viewer/demo. |
| `public/data/sequences` | 178,793 | 1.834 GB | Frame-level keypoint JSON files grouped by sign sentence sequence. |
| `public/data/compare` | 314 | 4.5 MB | Interpolation/comparison keypoint JSON samples. |
| `public/videos` | 1,062 | 5.519 GB | MP4 source/reference videos for the sequences. |
| `public/models` | 1 | 13.8 MB | Browser-served 3D model asset, `model.glb`. |
| `generated` | 3 | 620.8 MB | Generated correction/multiview JSON datasets. |
| `tmp_frame_checks` | 12 | 19.4 MB | Temporary frame-check outputs. |

## Key Data Details

### `public/data`

File types:

| Extension | Count |
|---|---:|
| `.json` | 179,256 |
| `.gitkeep` | 1 |

Top-level metadata/sample files included:

```text
compare-manifest-boundary-policy.json
compare-manifest.json
interpolation-compare-registry.json
multiview-analysis.json
sample-frame.json
sample-sequence-manifest.json
sen-correction-profile.json
sequence-manifest.json
```

### `public/data/sequences`

The sequence data contains 1,061 sequence directories. Each directory contains frame-by-frame keypoint JSON files.

Example sequence directories:

```text
SEN_NIA_SL_SEN0001_REAL01_F
SEN_NIA_SL_SEN0002_REAL01_F
SEN_NIA_SL_SEN0003_REAL01_F
SEN_NIA_SL_SEN0004_REAL01_F
SEN_NIA_SL_SEN0005_REAL01_F
SEN_NIA_SL_SEN0006_REAL01_F
SEN_NIA_SL_SEN0007_REAL01_F
SEN_NIA_SL_SEN0008_REAL01_F
SEN_NIA_SL_SEN0009_REAL01_F
SEN_NIA_SL_SEN0010_REAL01_F
SEN_NIA_SL_SEN0011_REAL01_F
SEN_NIA_SL_SEN0012_REAL01_F
```

Example file naming pattern:

```text
SEN_NIA_SL_SEN0001_REAL01_F_000000000000_keypoints.json
SEN_NIA_SL_SEN0001_REAL01_F_000000000001_keypoints.json
```

### `public/videos`

File types:

| Extension | Count |
|---|---:|
| `.mp4` | 1,062 |

The largest copied videos were under `public/videos/sequences`.

Example large video files:

```text
public/videos/sequences/SEN_NIA_SL_SEN0238_REAL01_F.mp4
public/videos/sequences/SEN_NIA_SL_SEN0240_REAL01_F.mp4
public/videos/sequences/SEN_NIA_SL_SEN0217_REAL01_F.mp4
public/videos/sequences/SEN_NIA_SL_SEN0239_REAL01_F.mp4
public/videos/sequences/SEN_NIA_SL_SEN0241_REAL01_F.mp4
```

### `generated`

Generated files included:

| File | Size |
|---|---:|
| `sen-correction-dataset.json` | 478.3 MB |
| `sen-multiview-labels.json` | 142.5 MB |
| `sen-correction-benchmark.json` | < 1 MB |

## Deletion Performed

The following copied data/generated folders were removed from `S14P31E104/3D` after this inventory was written:

```text
public/data
public/videos
generated
tmp_frame_checks
```

Approximate space recovered: 7.996 GB.

## Not Deleted

The following folders/files were left in place because they are project code, dependencies, build output, or small runtime assets rather than the copied dataset itself:

```text
src
scripts
docs
public/models/model.glb
dist
node_modules
package.json
package-lock.json
vite.config.js
README.md
```

For Git upload, `node_modules` and `dist` should still be excluded or removed separately because they are reproducible from `package-lock.json` and the build command.
