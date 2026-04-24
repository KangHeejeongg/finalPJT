import fs from 'node:fs/promises';
import path from 'node:path';
import {
  HAND_SIDES,
  CORRECTION_EPSILON,
  computeCollisionLabel,
} from '../src/lib/sen-correction.js';

const projectRoot = process.cwd();
const trainingRoot = process.env.TRAINING_DATA_ROOT ??
  path.resolve(projectRoot, '..', '수어 영상', '1.Training');
const manifestPath = path.join(projectRoot, 'public', 'data', 'sequence-manifest.json');
const outputDir = path.join(projectRoot, 'generated');
const outputPath = path.join(outputDir, 'sen-multiview-labels.json');
const sourceKeypointRoot = path.join(trainingRoot, '[라벨]01_real_sen_keypoint', '01');
const views = ['F', 'L', 'R', 'U', 'D'];

async function ensureDirectory(dirPath) {
  await fs.mkdir(dirPath, { recursive: true });
}

async function readJson(filePath) {
  const raw = await fs.readFile(filePath, 'utf8');
  return JSON.parse(raw.replace(/^\uFEFF/, ''));
}

async function pathExists(targetPath) {
  try {
    await fs.access(targetPath);
    return true;
  } catch {
    return false;
  }
}

function getSourceKey(sequenceKey) {
  return sequenceKey.replace(/^SEN_/, '').replace(/^WORD_/, '');
}

async function readFrameForView(sourceKey, view, fileName) {
  const dirPath = path.join(sourceKeypointRoot, sourceKey.replace(/_F$/, `_${view}`));
  const resolvedFile = fileName
    .replace(/^SEN_/, '')
    .replace(/^WORD_/, '')
    .replace(sourceKey, sourceKey.replace(/_F$/, `_${view}`));
  const filePath = path.join(dirPath, resolvedFile);

  if (!(await pathExists(filePath))) {
    return null;
  }

  return readJson(filePath);
}

async function buildLabels() {
  const manifest = await readJson(manifestPath);
  const sequences = (manifest.sequences ?? []).filter((sequence) => sequence.category === 'SEN');
  const rows = [];
  const sequencesSummary = {};
  let skippedFrames = 0;

  for (const sequence of sequences) {
    const sourceKey = getSourceKey(sequence.key);
    let sequenceRowCount = 0;

    for (const fileName of sequence.files) {
      const frameNumber = Number(fileName.match(/_(\d{12})_keypoints\.json$/)?.[1] ?? 0);
      const viewFrames = {};

      for (const view of views) {
        viewFrames[view] = await readFrameForView(sourceKey, view, fileName);
      }

      if (views.some((view) => !viewFrames[view])) {
        skippedFrames += 1;
        continue;
      }

      for (const handSide of HAND_SIDES) {
        const label = computeCollisionLabel(viewFrames.F, viewFrames, handSide, {
          sequenceId: sequence.id,
          frameNumber,
          epsilon: CORRECTION_EPSILON,
        });

        if (!label) {
          continue;
        }

        rows.push(label);
        sequenceRowCount += 1;
      }
    }

    sequencesSummary[sequence.id] = {
      labelRows: sequenceRowCount,
      frames: sequence.files.length,
    };
  }

  return {
    generatedAt: new Date().toISOString(),
    epsilon: CORRECTION_EPSILON,
    skippedFrames,
    rows,
    sequences: sequencesSummary,
  };
}

async function main() {
  await ensureDirectory(outputDir);
  const labels = await buildLabels();
  await fs.writeFile(outputPath, `${JSON.stringify(labels, null, 2)}\n`, 'utf8');
  console.log(`Wrote ${outputPath}`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
