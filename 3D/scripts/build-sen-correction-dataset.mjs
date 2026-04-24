import fs from 'node:fs/promises';
import path from 'node:path';
import {
  computeArmCorrectionFeaturesFromFrame,
  featureVectorFromMetrics,
} from '../src/lib/sen-correction.js';

const projectRoot = process.cwd();
const manifestPath = path.join(projectRoot, 'public', 'data', 'sequence-manifest.json');
const labelsPath = path.join(projectRoot, 'generated', 'sen-multiview-labels.json');
const outputDir = path.join(projectRoot, 'generated');
const outputPath = path.join(outputDir, 'sen-correction-dataset.json');

async function ensureDirectory(dirPath) {
  await fs.mkdir(dirPath, { recursive: true });
}

async function readJson(filePath) {
  const raw = await fs.readFile(filePath, 'utf8');
  return JSON.parse(raw.replace(/^\uFEFF/, ''));
}

async function buildDataset() {
  const manifest = await readJson(manifestPath);
  const labels = await readJson(labelsPath);
  const labelMap = new Map(
    labels.rows.map((row) => [`${row.sequenceId}:${row.frameNumber}:${row.handSide}`, row]),
  );
  const sequences = (manifest.sequences ?? []).filter((sequence) => sequence.category === 'SEN');
  const rows = [];

  for (const sequence of sequences) {
    for (const fileName of sequence.files) {
      const frameNumber = Number(fileName.match(/_(\d{12})_keypoints\.json$/)?.[1] ?? 0);
      const framePath = path.join(
        projectRoot,
        'public',
        sequence.frameDir.replace(/^\/data\//, 'data/'),
        fileName,
      );
      const frameData = await readJson(framePath);

      for (const handSide of ['left', 'right']) {
        const label = labelMap.get(`${sequence.id}:${frameNumber}:${handSide}`);

        if (!label) {
          continue;
        }

        const metrics = computeArmCorrectionFeaturesFromFrame(frameData, handSide);

        if (!metrics) {
          continue;
        }

        rows.push({
          sequenceId: sequence.id,
          category: sequence.category,
          frameNumber,
          handSide,
          features: featureVectorFromMetrics(metrics),
          label,
        });
      }
    }
  }

  return {
    generatedAt: new Date().toISOString(),
    rows,
  };
}

async function main() {
  await ensureDirectory(outputDir);
  const dataset = await buildDataset();
  await fs.writeFile(outputPath, `${JSON.stringify(dataset, null, 2)}\n`, 'utf8');
  console.log(`Wrote ${outputPath}`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
