import fs from 'node:fs/promises';
import path from 'node:path';

const projectRoot = process.cwd();
const trainingRoot = process.env.TRAINING_DATA_ROOT ??
  path.resolve(projectRoot, '..', '수어 영상', '1.Training');
const allowedCategories = new Set(
  (process.env.TRAINING_DATA_CATEGORIES ?? 'WORD,SEN')
    .split(',')
    .map((value) => value.trim().toUpperCase())
    .filter(Boolean),
);

const publicVideoRoot = path.join(projectRoot, 'public', 'videos', 'sequences');
const publicFrameRoot = path.join(projectRoot, 'public', 'data', 'sequences');
const manifestPath = path.join(projectRoot, 'public', 'data', 'sequence-manifest.json');
const sampleManifestPath = path.join(projectRoot, 'public', 'data', 'sample-sequence-manifest.json');

const datasetSpecs = [
  {
    category: 'WORD',
    videoRoot: path.join(trainingRoot, '[원천]01_real_word_video', '01'),
    keypointRoot: path.join(trainingRoot, '[라벨]01_real_word_keypoint', '01'),
  },
  {
    category: 'SEN',
    videoRoot: path.join(trainingRoot, '[원천]01_real_sen_video', '01'),
    keypointRoot: path.join(trainingRoot, '[라벨]01_real_sen_keypoint', '01'),
  },
].filter((spec) => allowedCategories.has(spec.category));

function compareNatural(a, b) {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' });
}

async function ensureDirectory(dirPath) {
  await fs.mkdir(dirPath, { recursive: true });
}

async function clearDirectory(dirPath) {
  await fs.rm(dirPath, { recursive: true, force: true });
  await ensureDirectory(dirPath);
}

async function pathExists(targetPath) {
  try {
    await fs.access(targetPath);
    return true;
  } catch {
    return false;
  }
}

async function listDirectories(dirPath) {
  const entries = await fs.readdir(dirPath, { withFileTypes: true });
  return entries
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name)
    .sort(compareNatural);
}

async function listFiles(dirPath) {
  const entries = await fs.readdir(dirPath, { withFileTypes: true });
  return entries
    .filter((entry) => entry.isFile())
    .map((entry) => entry.name)
    .sort(compareNatural);
}

function extractSequenceId(category, sequenceKey) {
  const match = sequenceKey.match(new RegExp(`${category}(\\d+)_`, 'i'));
  return match?.[1] ?? sequenceKey;
}

async function copyFile(sourcePath, destinationPath) {
  await ensureDirectory(path.dirname(destinationPath));
  await fs.copyFile(sourcePath, destinationPath);
}

async function copyDirectory(sourceDir, destinationDir) {
  await fs.cp(sourceDir, destinationDir, { recursive: true, force: true });
}

async function rewriteFrameFiles(sequence) {
  const destinationDir = path.join(publicFrameRoot, sequence.key);

  for (const fileName of sequence.files) {
    const sourceFileName = fileName.replace(sequence.key, sequence.sourceKey);

    if (sourceFileName === fileName) {
      continue;
    }

    const sourcePath = path.join(destinationDir, sourceFileName);
    const destinationPath = path.join(destinationDir, fileName);
    const json = JSON.parse(await fs.readFile(sourcePath, 'utf8'));

    await fs.writeFile(destinationPath, `${JSON.stringify(json)}\n`, 'utf8');
    await fs.rm(sourcePath, { force: true });
  }
}

async function collectSequencesForSpec(spec) {
  if (!(await pathExists(spec.videoRoot)) || !(await pathExists(spec.keypointRoot))) {
    return [];
  }

  const sequenceDirs = (await listDirectories(spec.keypointRoot))
    .filter((name) => name.endsWith('_F'));

  const sequences = [];

  for (const sourceKey of sequenceDirs) {
    const frameSourceDir = path.join(spec.keypointRoot, sourceKey);
    const frameFiles = (await listFiles(frameSourceDir))
      .filter((name) => name.endsWith('.json'));

    if (!frameFiles.length) {
      continue;
    }

    const videoSourcePath = path.join(spec.videoRoot, `${sourceKey}.mp4`);

    if (!(await pathExists(videoSourcePath))) {
      continue;
    }

    const shortId = extractSequenceId(spec.category, sourceKey);
    const publicKey = `${spec.category}_${sourceKey}`;

    await copyFile(videoSourcePath, path.join(publicVideoRoot, `${publicKey}.mp4`));
    await copyDirectory(frameSourceDir, path.join(publicFrameRoot, publicKey));

    sequences.push({
      id: `${spec.category}-${shortId}`,
      label: `${spec.category} ${shortId}`,
      category: spec.category,
      sourceKey,
      key: publicKey,
      video: `/videos/sequences/${publicKey}.mp4`,
      frameDir: `/data/sequences/${publicKey}`,
      files: frameFiles.map((fileName) => fileName.replace(sourceKey, publicKey)),
    });
  }

  for (const sequence of sequences) {
    await rewriteFrameFiles(sequence);
  }
  return sequences;
}

async function buildManifest() {
  const collected = await Promise.all(datasetSpecs.map((spec) => collectSequencesForSpec(spec)));
  const sequences = collected
    .flat()
    .sort((a, b) => compareNatural(a.label, b.label))
    .map(({ sourceKey, ...sequence }) => sequence);

  return { sequences };
}

async function main() {
  await clearDirectory(publicVideoRoot);
  await clearDirectory(publicFrameRoot);

  const manifest = await buildManifest();

  await fs.writeFile(
    manifestPath,
    `${JSON.stringify(manifest, null, 2)}\n`,
    'utf8',
  );

  const sampleFiles = manifest.sequences[0]?.files ?? [];
  await fs.writeFile(
    sampleManifestPath,
    `${JSON.stringify({ files: sampleFiles }, null, 2)}\n`,
    'utf8',
  );

  console.log(`Synced ${manifest.sequences.length} training sequences from ${trainingRoot}`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
