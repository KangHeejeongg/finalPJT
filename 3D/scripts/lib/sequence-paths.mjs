import path from 'node:path';

export function publicSequenceFrameDir(projectRoot, sequence) {
  return path.join(projectRoot, 'public', sequence.frameDir.replace(/^\/data\//, 'data/'));
}

export function publicSequenceFramePath(projectRoot, sequence, fileName) {
  return path.join(publicSequenceFrameDir(projectRoot, sequence), fileName);
}

export function sourceViewKey(sourceKey, view) {
  return sourceKey.replace(/_F$/, `_${view}`);
}
