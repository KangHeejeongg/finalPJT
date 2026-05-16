import assert from 'node:assert/strict';
import test from 'node:test';

import { clampFaceMorphs } from './face-morph-safety.js';

test('face morph safety disables eye-wide morphs', () => {
  assert.deepEqual(
    clampFaceMorphs({
      eyeWideLeft: 0.9,
      eyeWideRight: 0.7,
      eyeBlinkLeft: 0.8,
    }),
    {
      eyeWideLeft: 0,
      eyeWideRight: 0,
      eyeBlinkLeft: 0.8,
    },
  );
});

test('face morph safety clamps invalid morph values to the valid range', () => {
  assert.deepEqual(
    clampFaceMorphs({
      mouthOpen: 1.5,
      mouthPucker: -0.25,
    }),
    {
      mouthOpen: 1,
      mouthPucker: 0,
    },
  );
});
