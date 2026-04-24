import './compare.css';

const urlParams = new URLSearchParams(window.location.search);
const compareManifestPath = urlParams.get('manifest') || '/data/compare-manifest.json';
const initialPairId = urlParams.get('pair');

const compareEyebrowEl = document.querySelector('#compare-eyebrow');
const compareTitleEl = document.querySelector('#compare-title');
const pairSelectEl = document.querySelector('#pair-select');
const metricSummaryEl = document.querySelector('#metric-summary');
const progressRangeEl = document.querySelector('#progress-range');
const progressLabelEl = document.querySelector('#progress-label');
const leftTitleEl = document.querySelector('#left-title');
const rightTitleEl = document.querySelector('#right-title');
const leftMetaEl = document.querySelector('#left-meta');
const rightMetaEl = document.querySelector('#right-meta');
const leftDetailEl = document.querySelector('#left-detail');
const rightDetailEl = document.querySelector('#right-detail');
const leftFrameEl = document.querySelector('#left-frame');
const rightFrameEl = document.querySelector('#right-frame');
const playButtonEl = document.querySelector('#compare-play');
const stopButtonEl = document.querySelector('#compare-stop');
const resetButtonEl = document.querySelector('#compare-reset');

const state = {
  manifest: null,
  currentPair: null,
  playing: false,
  startTime: 0,
  durationSeconds: 1,
  lastRatio: 0,
  rafId: null,
  readyViewers: new Set(),
  reportCache: new Map(),
};

function viewerUrl(sequenceId) {
  const params = new URLSearchParams({
    embed: '1',
    manifest: compareManifestPath,
    sequence: sequenceId,
  });
  return `/index.html?${params.toString()}`;
}

function applyManifestMeta(manifest) {
  const meta = manifest?.meta ?? {};
  compareEyebrowEl.textContent = meta.eyebrow ?? 'Compare';
  compareTitleEl.textContent = meta.title ?? '원본 vs Word 기반 보간';
}

function postToFrame(frameEl, command, payload = {}) {
  frameEl.contentWindow?.postMessage(
    {
      source: 'sign-avatar-compare',
      command,
      ...payload,
    },
    '*',
  );
}

function findSequence(sequenceId) {
  return state.manifest?.sequences?.find((sequence) => sequence.id === sequenceId) ?? null;
}

function sequenceDuration(sequence) {
  const fps = Number(sequence?.fps) || 30;
  const frameCount = Array.isArray(sequence?.files) ? sequence.files.length : 0;
  return frameCount > 0 ? frameCount / fps : 0;
}

async function loadPairReport(pair) {
  if (!pair?.report) {
    return null;
  }

  if (state.reportCache.has(pair.report)) {
    return state.reportCache.get(pair.report);
  }

  const response = await fetch(pair.report);
  if (!response.ok) {
    return null;
  }

  const report = await response.json();
  state.reportCache.set(pair.report, report);
  return report;
}

function formatSentenceDetail(report, sequence) {
  const sentenceId = report?.sentence_id ?? sequence?.meta?.sentenceId ?? '-';
  const labels = Array.isArray(report?.labels) ? report.labels.filter(Boolean) : [];
  if (!labels.length) {
    return `문장 ID: ${sentenceId}`;
  }
  return `문장 ID: ${sentenceId} | 문장: ${labels.join(' / ')}`;
}

function formatWordDetail(report, pair) {
  const labels = Array.isArray(report?.labels)
    ? report.labels.filter(Boolean)
    : [];
  if (labels.length) {
    return `사용 단어: ${labels.join(', ')}`;
  }

  const wordIds = Array.isArray(report?.word_ids)
    ? report.word_ids
    : Array.isArray(pair?.word_ids)
      ? pair.word_ids
      : [];
  if (!wordIds.length) {
    return '사용 단어: -';
  }
  return `사용 단어: ${wordIds.join(', ')}`;
}

function updateMetrics(pair) {
  const metrics = pair?.metrics ?? {};
  const pose = metrics.pose_mean_l2?.toFixed?.(2) ?? '-';
  const left = metrics.left_hand_mean_l2?.toFixed?.(2) ?? '-';
  const right = metrics.right_hand_mean_l2?.toFixed?.(2) ?? '-';
  metricSummaryEl.textContent = `pose ${pose} | left hand ${left} | right hand ${right}`;
}

function updateProgress(ratio) {
  const clamped = Math.max(0, Math.min(1, ratio));
  state.lastRatio = clamped;
  progressRangeEl.value = String(Math.round(clamped * 1000));
  progressLabelEl.textContent = `${Math.round(clamped * 100)}%`;
}

async function renderPair(pair) {
  state.currentPair = pair;
  state.readyViewers.clear();
  state.durationSeconds = Math.max(
    sequenceDuration(findSequence(pair.leftSequenceId)),
    sequenceDuration(findSequence(pair.rightSequenceId)),
    0.001,
  );

  const leftSequence = findSequence(pair.leftSequenceId);
  const rightSequence = findSequence(pair.rightSequenceId);
  const report = await loadPairReport(pair);

  leftTitleEl.textContent = leftSequence?.meta?.panelTitle ?? leftSequence?.label ?? pair.leftSequenceId;
  rightTitleEl.textContent = rightSequence?.meta?.panelTitle ?? rightSequence?.label ?? pair.rightSequenceId;
  leftMetaEl.textContent = `${leftSequence?.files?.length ?? 0} frames @ ${leftSequence?.fps ?? '-'} fps`;
  rightMetaEl.textContent = `${rightSequence?.files?.length ?? 0} frames @ ${rightSequence?.fps ?? '-'} fps`;
  leftDetailEl.textContent = formatSentenceDetail(report, leftSequence);
  rightDetailEl.textContent = formatWordDetail(report, pair);
  updateMetrics(pair);
  updateProgress(0);

  leftFrameEl.src = viewerUrl(pair.leftSequenceId);
  rightFrameEl.src = viewerUrl(pair.rightSequenceId);
}

function stopPlayback() {
  state.playing = false;
  if (state.rafId !== null) {
    window.cancelAnimationFrame(state.rafId);
    state.rafId = null;
  }
}

function broadcastRatio(ratio) {
  postToFrame(leftFrameEl, 'show-frame-ratio', { ratio });
  postToFrame(rightFrameEl, 'show-frame-ratio', { ratio });
}

function tick(now) {
  if (!state.playing) {
    return;
  }

  const elapsed = (now - state.startTime) / 1000;
  const ratio = Math.min(1, elapsed / state.durationSeconds);
  broadcastRatio(ratio);
  updateProgress(ratio);

  if (ratio >= 1) {
    stopPlayback();
    return;
  }

  state.rafId = window.requestAnimationFrame(tick);
}

function playPlayback() {
  if (!state.currentPair) {
    return;
  }

  stopPlayback();
  updateProgress(0);
  broadcastRatio(0);
  state.playing = true;
  state.startTime = performance.now();
  state.rafId = window.requestAnimationFrame(tick);
}

function resetPlayback() {
  stopPlayback();
  updateProgress(0);
  broadcastRatio(0);
}

function populatePairSelect(pairs) {
  pairSelectEl.innerHTML = '';
  pairs.forEach((pair) => {
    const option = document.createElement('option');
    option.value = pair.id;
    option.textContent = pair.label ?? pair.id;
    pairSelectEl.append(option);
  });
}

async function loadCompareManifest() {
  const response = await fetch(compareManifestPath);
  if (!response.ok) {
    throw new Error(`Failed to load compare manifest: ${response.status}`);
  }
  state.manifest = await response.json();
  return state.manifest;
}

function bindUi() {
  playButtonEl.addEventListener('click', () => playPlayback());
  stopButtonEl.addEventListener('click', () => stopPlayback());
  resetButtonEl.addEventListener('click', () => resetPlayback());
  pairSelectEl.addEventListener('change', (event) => {
    const nextPair = state.manifest?.pairs?.find((pair) => pair.id === event.target.value);
    if (nextPair) {
      stopPlayback();
      renderPair(nextPair).catch((error) => {
        console.error(error);
      });
    }
  });
  progressRangeEl.addEventListener('input', (event) => {
    stopPlayback();
    const ratio = Number(event.target.value) / 1000;
    updateProgress(ratio);
    broadcastRatio(ratio);
  });

  window.addEventListener('message', (event) => {
    const message = event.data;
    if (!message || message.source !== 'sign-avatar-viewer' || message.type !== 'viewer-ready') {
      return;
    }

    const sequenceId = message.sequenceId;
    if (!sequenceId) {
      return;
    }

    state.readyViewers.add(sequenceId);
    if (
      state.currentPair &&
      state.readyViewers.has(state.currentPair.leftSequenceId) &&
      state.readyViewers.has(state.currentPair.rightSequenceId)
    ) {
      broadcastRatio(state.lastRatio);
    }
  });
}

async function init() {
  bindUi();
  const manifest = await loadCompareManifest();
  applyManifestMeta(manifest);
  const pairs = Array.isArray(manifest?.pairs) ? manifest.pairs : [];

  if (!pairs.length) {
    throw new Error('No compare pairs found in compare manifest.');
  }

  populatePairSelect(pairs);
  pairSelectEl.hidden = pairs.length <= 1;
  const pair =
    pairs.find((entry) => entry.id === initialPairId) ??
    pairs[0];
  pairSelectEl.value = pair.id;
  await renderPair(pair);
}

init().catch((error) => {
  console.error(error);
  compareTitleEl.textContent = error.message;
});
