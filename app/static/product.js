'use strict';

const $ = id => document.getElementById(id);
const ui = {
  source: null, archive: null, archiveInfo: null, result: null, resultSource: null,
  analysis: null, prediction: null, neural: null, models: null, busy: false,
  view: null, loadedExperiments: false, loadedWorkflows: false,
};
const MiB = 1024 ** 2;
const views = ['overview', 'compress', 'restore', 'insights', 'experiments', 'mlops', 'help'];
const number = (value, digits = 2) => Number.isFinite(value) ?
  value.toLocaleString(undefined, {maximumFractionDigits: digits}) : 'Unavailable';
const size = value => {
  if (!Number.isFinite(value)) return 'Unavailable';
  const absolute = Math.abs(value);
  return absolute < 1024 ? number(value, 0) + ' B' :
    absolute < MiB ? number(value / 1024) + ' KiB' : number(value / MiB) + ' MiB';
};
const codecName = value => {
  if (!value) return 'Unavailable';
  if (value.startsWith('text_neural_')) return value.includes('adaptive') ? 'Adaptive neural text' : 'Fixed neural text';
  if (value.startsWith('text_bigram')) return 'Bigram text';
  if (value.startsWith('text_zero')) return 'Zero-order text';
  if (value.startsWith('audio_')) return 'Learned audio';
  return {raw: 'Raw storage', gzip: 'Gzip', bzip2: 'Bzip2', lzma: 'LZMA', zstd: 'Zstandard'}[value] || value;
};
function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
}
function status(id, message, tone = '') {
  const el = $(id);
  el.hidden = !message;
  if (el.textContent !== message) el.textContent = message;
  el.dataset.tone = tone;
}
function facts(entries, className = 'facts') {
  const list = node('dl', undefined, className);
  for (const [label, value] of entries) {
    const row = node('div');
    row.append(node('dt', label), node('dd', String(value ?? 'Unavailable')));
    list.append(row);
  }
  return list;
}
function table(columns, rows) {
  const wrapper = node('div', undefined, 'table-wrap');
  const output = node('table');
  const head = output.createTHead().insertRow();
  for (const label of columns) {
    const th = node('th', label);
    th.scope = 'col';
    head.append(th);
  }
  const body = output.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) row.append(node('td', String(value ?? 'Unavailable')));
  }
  wrapper.append(output);
  return wrapper;
}
function section(parent, title, description) {
  const area = node('section');
  area.append(node('h3', title));
  if (description) area.append(node('p', description, 'fine'));
  parent.append(area);
  return area;
}
function bar(parent, label, count, scale, caption) {
  const row = node('div', undefined, 'bar');
  const track = node('i');
  track.setAttribute('aria-hidden', 'true');
  const fill = node('b');
  fill.style.width = Math.min(100, 100 * count / Math.max(1, scale)) + '%';
  track.append(fill);
  row.append(node('span', label), track, node('span', caption));
  parent.append(row);
}
function go(view) {
  if (location.hash !== '#' + view) location.hash = view;
}
function renderView() {
  const wanted = location.hash.slice(1);
  if (wanted === 'content') return;
  const view = views.includes(wanted) ? wanted : 'overview';
  if (ui.view === view) return;
  const initial = ui.view === null;
  ui.view = view;
  for (const panel of document.querySelectorAll('[data-view]')) panel.hidden = panel.dataset.view !== view;
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === '#' + view) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  const heading = document.querySelector('[data-view="' + view + '"] h1');
  document.title = heading.textContent + ' · OmniCompress AI';
  if (!initial) heading.focus();
  if (view === 'experiments' && !ui.loadedExperiments) loadExperiments();
  if (view === 'mlops' && !ui.loadedWorkflows) loadWorkflows();
}
window.addEventListener('hashchange', renderView);
document.querySelector('.skip').addEventListener('click', (event) => {
  event.preventDefault();
  $('content').focus();
});

const stageGroups = [
  ['Reading the file', ['file_validation', 'archive_validation']],
  ['Analyzing file characteristics', ['file_type_recognition', 'feature_extraction']],
  ['Evaluating compression options', ['classification', 'regression', 'compression_trial']],
  ['Selecting an algorithm', ['codec_selection', 'recommendation_ranking', 'legacy_model_inference']],
  ['Compressing', ['compression_and_archive_assembly', 'compression_progress']],
  ['Preparing the archive', []],
  ['Verifying integrity', ['decompression_and_integrity_verification']],
];
const stageNames = {
  pca_transform: 'Project file features (PCA)', cluster_assignment: 'Find the closest cluster',
  classification: 'Classify the file', regression: 'Predict sizes and times',
  association_rules: 'Check association rules', recommendation_ranking: 'Rank codecs',
  audio_time_series: 'Forecast audio samples', neural_probability_sample: 'Inspect next-byte probabilities',
};
let monitor = null;
function startMonitor(surface, operation) {
  const target = $(surface + '-process');
  $(surface === 'compress' ? 'process-empty' : 'restore-empty').hidden = true;
  const groups = operation === 'compress' ? stageGroups :
    operation === 'verify' || operation === 'decompress' ? [stageGroups[0], stageGroups[6]] :
    stageGroups.slice(0, 4);
  const message = node('p', 'Uploading or waiting for the service.', 'fine');
  message.setAttribute('role', 'status');
  const progress = node('progress');
  progress.setAttribute('aria-label', 'Current processing progress');
  const list = node('ol', undefined, 'steps');
  const items = groups.map(([label]) => {
    const item = node('li');
    item.append(node('span', label), node('small', 'Pending'));
    list.append(item);
    return item;
  });
  const inspector = node('details');
  const events = node('div');
  inspector.append(node('summary', 'Technical inspector'), events);
  inspector.hidden = true;
  target.replaceChildren(message, progress, list, inspector);
  monitor = {operation, groups, items, message, progress, inspector, events, last: null};
}
function renderJob(job) {
  if (!monitor || !job) return;
  monitor.last = job;
  const recent = new Map(job.events.map(event => [event.stage, event]));
  monitor.groups.forEach(([, aliases], index) => {
    const stageEvents = aliases.map(alias => recent.get(alias)).filter(Boolean);
    const status = stageEvents.some(event => event.status === 'failed') ? 'failed' :
      stageEvents.some(event => event.status === 'completed') ? 'completed' :
      stageEvents.some(event => event.status === 'running') ? 'running' :
      stageEvents.length || job.status === 'completed' && aliases.length ? 'skipped' : 'pending';
    setStage(index, status);
  });
  const bytes = recent.get('compression_progress')?.details;
  monitor.progress.hidden = job.status !== 'running';
  if (job.status === 'running' && bytes?.total_bytes > 0) {
    monitor.progress.max = bytes.total_bytes;
    monitor.progress.value = bytes.bytes_completed;
    monitor.message.textContent = 'Processed ' + size(bytes.bytes_completed) + ' of ' + size(bytes.total_bytes) +
      (bytes.candidate ? ' with ' + codecName(bytes.candidate) : '') + '.';
  } else {
    monitor.progress.removeAttribute('value');
    monitor.message.textContent = job.status === 'running' ? 'Processing on the server.' :
      job.status === 'completed' ? 'Server processing completed.' : 'The server reported a failed operation.';
  }
  monitor.inspector.hidden = !job.events.length;
  if (monitor.inspector.open) renderEventTable();
  monitor.inspector.ontoggle = () => { if (monitor.inspector.open) renderEventTable(); };
}
function renderEventTable() {
  const list = monitor.last?.events.filter(event => event.status !== 'running').slice(-40) || [];
  monitor.events.replaceChildren(table(['Backend step', 'State', 'Time'], list.map(event =>
    [stageNames[event.stage] || event.stage.replaceAll('_', ' '), event.status,
      event.duration_ms === null ? '—' : number(event.duration_ms, 3) + ' ms'])));
}
function setStage(index, state) {
  const item = monitor?.items[index];
  if (!item) return;
  item.dataset.state = state;
  item.lastElementChild.textContent = state[0].toUpperCase() + state.slice(1);
}
function operationError(response, detail) {
  if (Array.isArray(detail)) detail = detail.map(item => item.msg).join('; ');
  const message = typeof detail === 'string' ? detail : '';
  if (response.status === 413) return 'This file exceeds the server upload limit. Choose a smaller file.';
  if (/unknown codec|decoder artifact|decoder model/i.test(message)) return 'The required decoder is unavailable. Ask the service operator to restore it.';
  if (/checksum|corrupt|archive magic|truncated|unsupported archive/i.test(message)) return 'This archive could not be verified. Check that it is a complete, supported .omni file. ' + message;
  if (response.status === 503 && /model|manifest/i.test(message)) return 'The approved AI model is unavailable. Try Fast, Maximum, or a manual algorithm.';
  return message || 'The service could not complete the request (HTTP ' + response.status + ').';
}
async function post(path, file, fields = {}, surface = 'compress') {
  const operation = path.split('/').pop();
  startMonitor(surface, operation);
  const body = new FormData();
  body.append('file', file, file.name);
  for (const [key, value] of Object.entries(fields)) body.append(key, value);
  const id = crypto.randomUUID();
  const endpoint = '/api/v1/jobs/' + id;
  let active = true;
  async function poll() {
    const response = await fetch(endpoint).catch(() => null);
    if (response?.ok) renderJob(await response.json());
  }
  const task = (async () => {
    while (active) {
      await poll().catch(() => {});
      if (active) await new Promise(resolve => setTimeout(resolve, 200));
    }
  })();
  let response;
  try {
    response = await fetch(path, {method: 'POST', body, headers: {'X-Omni-Job-ID': id}});
  } finally {
    active = false;
    await task;
    await poll().catch(() => {});
  }
  if (!response.ok) {
    const raw = await response.text();
    let detail = raw;
    try { detail = JSON.parse(raw).detail; } catch { /* Plain-text service errors. */ }
    throw new Error(operationError(response, detail));
  }
  return response;
}
function updateControls() {
  const choice = document.querySelector('input[value=ai_balanced]');
  choice.disabled = ui.busy || ui.models?.tabular_model_ready === false;
  if (ui.models?.tabular_model_ready === false && choice.checked) document.querySelector('input[value=fast]').checked = true;
  for (const id of ['source', 'archive', 'manual', 'codec', 'level', 'compare-zip']) $(id).disabled = ui.busy;
  for (const value of ['fast', 'maximum']) document.querySelector('input[value=' + value + ']').disabled = ui.busy;
  for (const id of ['analyze', 'insight-analyze', 'compress']) $(id).disabled = ui.busy || !ui.source;
  $('recommend').disabled = ui.busy || !ui.source || ui.models?.tabular_model_ready === false;
  for (const id of ['verify', 'restore']) $(id).disabled = ui.busy || !ui.archive || !ui.archiveInfo;
  for (const id of ['download-archive', 'result-verify', 'result-restore']) $(id).disabled = ui.busy || !ui.result;
}
async function run(target, action) {
  if (ui.busy) return;
  ui.busy = true;
  status(target, '');
  updateControls();
  try { await action(); }
  catch (error) {
    const canceled = error.name === 'AbortError';
    status(target, canceled ? 'Save canceled. You can try again.' : error.message, canceled ? '' : 'error');
    if (monitor) monitor.progress.hidden = true;
  } finally {
    ui.busy = false;
    updateControls();
  }
}
function bindDrop(input, zone, callback) {
  $(input).addEventListener('change', () => callback($(input).files[0] || null));
  const target = $(zone);
  target.addEventListener('dragover', event => {
    event.preventDefault();
    if (!ui.busy) target.dataset.over = 'true';
  });
  target.addEventListener('dragleave', () => { target.dataset.over = 'false'; });
  target.addEventListener('drop', event => {
    event.preventDefault();
    target.dataset.over = 'false';
    if (ui.busy || !event.dataTransfer.files.length) return;
    const transfer = new DataTransfer();
    transfer.items.add(event.dataTransfer.files[0]);
    $(input).files = transfer.files;
    callback(transfer.files[0]);
  });
}
function selectSource(file) {
  ui.source = file;
  ui.analysis = ui.prediction = ui.neural = ui.report = ui.result = ui.resultSource = null;
  $('results').hidden = true;
  $('manual').checked = false;
  $('manual-fields').hidden = true;
  $('codec').replaceChildren(new Option('Analyze a file to see eligible algorithms', ''));
  refreshLevels();
  $('source-file').hidden = !file;
  $('source-file').textContent = file ? file.name + ' · ' + size(file.size) : '';
  $('insight-file').textContent = file ? file.name + ' · ' + size(file.size) : 'Choose a source in Compress to begin.';
  $('media-warning').hidden = !file || !/\.(mp4|webm|mov|mkv|jpg|jpeg|png|zip|pdf|docx|mp3|flac)$/i.test(file.name);
  $('media-warning').textContent = 'This extension often indicates already-compressed content. Further lossless savings may be limited.';
  status('source-result', '');
  status('insight-status', '');
  renderInsights();
  updateControls();
}
bindDrop('source', 'source-drop', selectSource);
function refreshLevels() {
  const levels = ui.models?.codec_levels?.[$('codec').value] || [];
  $('level').replaceChildren(new Option('Default', ''), ...levels.map(level => new Option(String(level), level)));
  $('level').closest('#manual-fields').querySelector('label[for=level]').hidden = !levels.length;
  $('level').hidden = !levels.length;
}
$('codec').addEventListener('change', refreshLevels);
$('manual').addEventListener('change', () => { $('manual-fields').hidden = !$('manual').checked; });
document.querySelectorAll('input[name=mode]').forEach(el => el.addEventListener('change', () => {
  $('manual').checked = false;
  $('manual-fields').hidden = true;
}));
async function analyze() {
  if (!ui.source) throw new Error('Choose a source file first.');
  ui.analysis = await (await post('/api/v1/analyze', ui.source)).json();
  ui.prediction = ui.analysis.prediction;
  const selected = $('codec').value;
  const label = codec => (codec.startsWith('text_neural_') ? 'Neural: ' :
    codec.startsWith('text_') || codec.startsWith('audio_') ? 'Learned: ' : 'Traditional: ') + codecName(codec);
  $('codec').replaceChildren(new Option('Choose an algorithm', ''),
    ...ui.analysis.eligible_codecs.map(codec => new Option(label(codec), codec)));
  const availableNeural = ui.models?.neural_models || [];
  for (const entry of availableNeural) {
    if (ui.analysis.eligible_codecs.includes(entry.codec)) continue;
    const reason = ui.source.size > entry.max_input_bytes ? 'file exceeds ' + size(entry.max_input_bytes) :
      'UTF-8 text files only';
    const option = new Option(label(entry.codec) + ' · unavailable: ' + reason, entry.codec);
    option.disabled = true;
    $('codec').append(option);
  }
  $('neural-availability').textContent = !availableNeural.length ?
    'Neural model unavailable. Traditional methods remain available.' :
    availableNeural.some(entry => ui.analysis.eligible_codecs.includes(entry.codec)) ?
      'Fixed and adaptive neural text are available here. They use CPU inference and may take longer.' :
      'Neural text is unavailable for this file: ' +
        (ui.source.size > availableNeural[0].max_input_bytes ?
          'it exceeds ' + size(availableNeural[0].max_input_bytes) : 'only UTF-8 text is supported') + '.';
  if (ui.analysis.eligible_codecs.includes(selected)) $('codec').value = selected;
  refreshLevels();
  if (ui.analysis.likely_precompressed_container) {
    $('media-warning').hidden = false;
    $('media-warning').textContent = 'The service detected an already-compressed format. Compare complete archive sizes before keeping the result.';
  }
  renderInsights();
}
$('analyze').addEventListener('click', () => run('source-result', async () => {
  await analyze();
  go('insights');
  status('insight-status', 'File analysis completed.', 'complete');
}));
$('insight-analyze').addEventListener('click', () => run('insight-status', async () => {
  status('insight-status', 'Analyzing the selected file…');
  await analyze();
  status('insight-status', 'File analysis completed.', 'complete');
}));
$('recommend').addEventListener('click', () => run('insight-status', async () => {
  status('insight-status', 'Ranking eligible algorithms…');
  ui.prediction = await (await post('/api/v1/recommend', ui.source, {preference: $('preference').value})).json();
  renderInsights();
  status('insight-status', 'Ranking updated.', 'complete');
}));

async function saveResponse(response, handle, expected, target) {
  const writer = await handle.createWritable();
  let received = 0;
  try {
    for await (const chunk of response.body) {
      await writer.write(chunk);
      received += chunk.byteLength;
      status(target, 'Saving ' + size(received) + ' of ' + size(expected) + '.');
    }
    if (received !== expected) throw new Error('The browser received an incomplete file.');
    await writer.close();
  } catch (error) {
    await writer.abort().catch(() => {});
    throw error;
  }
}
function download(blob, name) {
  const link = node('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}
$('compress-form').addEventListener('submit', event => {
  event.preventDefault();
  run('source-result', async () => {
    const file = ui.source;
    if (!file) throw new Error('Choose a source file first.');
    if (file.size > (ui.models?.max_upload_bytes ?? 256 * MiB)) throw new Error('Choose a file within the upload limit.');
    const manual = $('manual').checked;
    const mode = manual ? 'manual' : document.querySelector('input[name=mode]:checked').value;
    const codec = manual ? $('codec').value : 'auto';
    if (manual && !codec) throw new Error('Analyze the file, then choose an eligible algorithm under Advanced options.');
    const handle = file.size > (ui.models?.in_memory_bytes ?? 8 * MiB) && window.showSaveFilePicker ?
      await window.showSaveFilePicker({suggestedName: file.name + '.omni'}) : null;
    const fields = {codec, mode, compare_zip: $('compare-zip').checked};
    if (manual && $('level').value) fields.level = $('level').value;
    status('source-result', 'Uploading and compressing the file…');
    const response = await post('/api/v1/compress', file, fields);
    const report = JSON.parse(response.headers.get('X-Omni-Report'));
    let result;
    setStage(5, 'running');
    if (handle) {
      await saveResponse(response, handle, report.archive_bytes, 'source-result');
      try { result = await handle.getFile(); }
      catch { status('archive-result', 'Choose the saved archive to verify or restore it.'); }
    } else {
      result = new File([await response.blob()], file.name + '.omni', {type: 'application/octet-stream'});
      if (result.size !== report.archive_bytes) throw new Error('The browser received an incomplete archive.');
    }
    setStage(5, 'completed');
    ui.result = result || null;
    ui.resultSource = result ? file : null;
    ui.neural = report.neural_inspector;
    renderInsights(report);
    renderResult(report, Number(response.headers.get('X-Omni-Encode-Ms')));
    status('source-result', handle ? 'Archive saved.' : 'Archive ready to download.', 'complete');
    $('result-title').focus();
  });
});
function renderResult(report, duration) {
  $('results').hidden = false;
  const output = $('compression-report');
  const more = report.bytes_saved < 0;
  const unchanged = report.bytes_saved === 0;
  const comparison = node('div');
  const largest = Math.max(report.original_bytes, report.archive_bytes, report.zip_archive_bytes || 0);
  bar(comparison, 'Original', report.original_bytes, largest, size(report.original_bytes));
  bar(comparison, 'Archive', report.archive_bytes, largest, size(report.archive_bytes));
  if (report.zip_archive_bytes !== null) bar(comparison, 'ZIP', report.zip_archive_bytes, largest, size(report.zip_archive_bytes));
  let guidance = more ? 'The archive is larger than the original. Keep the original if you do not need archive metadata.' :
    unchanged ? 'The archive is the same size as the original.' : 'The complete archive is smaller than the original.';
  if (report.zip_archive_bytes !== null && report.zip_archive_bytes < report.archive_bytes) guidance += ' The measured ZIP was smaller than the .omni archive.';
  const notice = node('p', guidance, 'notice');
  notice.dataset.tone = more ? 'warning' : '';
  output.replaceChildren(facts([
    ['Original', size(report.original_bytes)], ['Complete archive', size(report.archive_bytes)],
    [more ? 'Size added' : 'Bytes saved', size(Math.abs(report.bytes_saved)) + ' (' + number(Math.abs(report.reduction_percent)) + '%)'],
  ], 'stats'), comparison, notice, facts([
    ['Algorithm', codecName(report.selected_codec)], ['Compression duration', number(duration, 3) + ' ms'],
    ['Compression type', 'Lossless'],
    ['Integrity', report.lossless_verified ? 'Original bytes verified by the server' : 'Verification unavailable'],
    ['ZIP comparison', report.zip_archive_bytes === null ? report.zip_status : size(report.zip_archive_bytes)],
  ]));
  const detail = node('details');
  detail.append(node('summary', 'Archive measurements and selection'), node('p', report.explanation || '', 'fine'), facts([
    ['Stored chunk data', size(report.compressed_chunk_bytes)], ['Frame overhead', size(report.frame_overhead_bytes)],
    ['Header overhead', size(report.metadata_overhead_bytes)], ['Shared decoder size', size(report.shared_model_bytes || 0)],
    ['Raw chunk fallback', report.raw_chunk_count == null ? 'Not applicable' : report.raw_chunk_count + ' of ' + report.chunk_count],
    ['Predicted archive', report.prediction == null ? 'No applicable estimate' : size(report.prediction)],
  ]));
  if (report.trials.length) detail.append(table(['Measured algorithm', 'Level', 'Complete archive'], report.trials.map(trial =>
    [codecName(trial.codec), trial.level ?? 'Default', size(trial.archive_bytes)])));
  if (report.skipped.length) detail.append(node('p', report.skipped.join(' · '), 'fine'));
  output.append(detail);
}
$('download-archive').addEventListener('click', () => { if (ui.result) download(ui.result, ui.result.name); });

async function peekArchive(file) {
  const prefix = new Uint8Array(await file.slice(0, 13).arrayBuffer());
  if (prefix.length !== 13 || String.fromCharCode(...prefix.slice(0, 8)) !== 'OMNIARC\0') throw new Error('Choose a complete .omni archive.');
  const version = prefix[8];
  if (![1, 2, 3].includes(version)) throw new Error('This archive version is unsupported.');
  const length = new DataView(prefix.buffer).getUint32(9);
  if (length < 1 || length > 16384 || 13 + length > file.size) throw new Error('The archive header is incomplete or invalid.');
  const header = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(await file.slice(13, 13 + length).arrayBuffer()));
  if (!header || typeof header.filename !== 'string' || !header.filename ||
    header.filename.length > 255 || /[\\/:]/.test(header.filename) || ['.', '..'].includes(header.filename) ||
    Array.from(header.filename).some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127) ||
    typeof header.codec !== 'string' || !/^[\w-]{1,128}$/.test(header.codec) ||
    !Number.isSafeInteger(header.original_size) || header.original_size < 0 || header.original_size > 256 * MiB ||
    !Number.isSafeInteger(header.payload_size) || header.payload_size !== file.size - 13 - length ||
    typeof header.original_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(header.original_sha256)) {
    throw new Error('The archive header contains invalid metadata.');
  }
  return {...header, version};
}
async function selectArchive(file) {
  ui.archive = file;
  ui.archiveInfo = null;
  ui.archiveVerified = false;
  $('archive-metadata').replaceChildren();
  status('archive-result', '');
  updateControls();
  if (!file) return;
  try {
    const info = await peekArchive(file);
    if (ui.archive !== file) return;
    ui.archiveInfo = info;
    showArchiveInfo();
  } catch (error) {
    if (ui.archive === file) status('archive-result', error instanceof SyntaxError ? 'The archive header is unreadable.' : error.message, 'error');
  } finally { updateControls(); }
}
function showArchiveInfo() {
  const info = ui.archiveInfo;
  if (!info) return;
  const known = ui.models?.codec_levels && Object.hasOwn(ui.models.codec_levels, info.codec);
  const hash = ui.models?.decoder_model_sha256?.[info.codec];
  const available = info.model_sha256 ? known && hash === info.model_sha256 : known;
  $('archive-metadata').replaceChildren(facts([
    ['Original filename (header)', info.filename], ['Original size (header)', size(info.original_size)],
    ['Archive format', 'Version ' + info.version], ['Algorithm', codecName(info.codec)],
    ['Decoder', !ui.models ? 'Availability unknown' : available ? 'Available' : 'Required decoder unavailable'],
    ['Integrity', ui.archiveVerified ? 'Server decoded and checked the stored SHA-256' :
      'Header read only. Verify integrity to check recovered bytes.'],
  ]));
}
bindDrop('archive', 'archive-drop', selectArchive);
$('verify').addEventListener('click', () => run('archive-result', verifyArchive));
$('restore').addEventListener('click', () => run('archive-result', restoreArchive));
async function verifyArchive() {
  const result = await (await post('/api/v1/verify', ui.archive, {}, 'restore')).json();
  ui.archiveVerified = true;
  showArchiveInfo();
  status('archive-result', 'Verified ' + result.archive.filename + '. The server decoded the original size and matched the stored SHA-256.', 'complete');
}
$('result-verify').addEventListener('click', () => openResult(true));
$('result-restore').addEventListener('click', () => openResult(false));
async function openResult(verify) {
  if (!ui.result || ui.busy) return;
  $('archive').value = '';
  go('restore');
  await selectArchive(ui.result);
  if (verify && ui.archiveInfo) await run('archive-result', verifyArchive);
  else $('restore').focus();
}
async function restoreArchive() {
  const info = ui.archiveInfo;
  const file = ui.archive;
  if (!file || !info) throw new Error('Choose a readable .omni archive first.');
  const handle = info.original_size > (ui.models?.in_memory_bytes ?? 8 * MiB) && window.showSaveFilePicker ?
    await window.showSaveFilePicker({suggestedName: info.filename}) : null;
  const response = await post('/api/v1/decompress', file, {}, 'restore');
  if (response.headers.get('X-Omni-SHA256') !== info.original_sha256) throw new Error('Recovered checksum differs from the archive header.');
  if (handle) {
    await saveResponse(response, handle, info.original_size, 'archive-result');
  } else {
    const output = await response.blob();
    if (output.size !== info.original_size) throw new Error('The recovered file is incomplete.');
    if (output.size <= (ui.models?.in_memory_bytes ?? 8 * MiB)) {
      const digest = await hash(output);
      if (digest !== info.original_sha256) throw new Error('Recovered checksum differs from the archive header.');
      if (file === ui.result && ui.resultSource && digest !== await hash(ui.resultSource)) throw new Error('Recovered bytes differ from the selected source.');
    }
    download(output, info.filename);
  }
  ui.archiveVerified = true;
  showArchiveInfo();
  status('archive-result', 'Verified and downloaded ' + info.filename + ' · ' + size(info.original_size) + '.', 'complete');
}
async function hash(file) {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()));
  return [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
}


function insightCard(label, value, explanation, tone = 'blue', help = '') {
  const card = node('article', undefined, 'summary-card');
  card.dataset.color = tone;
  const heading = node('h2', label);
  if (help) {
    const tip = node('span', 'ⓘ', 'metric-tip');
    tip.title = help;
    tip.setAttribute('aria-label', help);
    tip.tabIndex = 0;
    heading.append(tip);
  }
  card.append(heading, node('strong', value, 'summary-value'), node('p', explanation, 'fine'));
  return card;
}
function friendlyType(type) {
  if (!type) return 'Waiting for analysis';
  if (type.includes('wordprocessingml')) return 'Word document';
  if (type.includes('pdf')) return 'PDF document';
  if (type.startsWith('text/')) return 'Text file';
  if (type.startsWith('audio/')) return 'Audio file';
  if (type.startsWith('image/')) return 'Image file';
  if (type.startsWith('video/')) return 'Video file';
  return type === 'application/octet-stream' ? 'Binary file' : type.replace('application/', '').replaceAll('-', ' ');
}
function renderInsightSummary(file, prediction, report) {
  const target = $('insight-summary');
  target.replaceChildren();
  if (!file) {
    target.append(ui.source ?
      insightCard('Your file', 'Ready to analyze', ui.source.name + ' · ' + size(ui.source.size) +
        '. Analyze it to identify the type and recommendation.', 'blue') :
      insightCard('Your file', 'Choose a file', 'Select a source in Compress, then analyze it to see a recommendation.', 'blue'));
    return;
  }
  const choice = prediction?.recommended_codec;
  const estimatedBytes = choice && prediction.predicted_archive_bytes?.[choice];
  const saved = Number.isFinite(estimatedBytes) ? file.size - estimatedBytes : null;
  const priority = {size: 'space saving', speed: 'encoding speed', balanced: 'size and speed'}[prediction?.preference] || 'your selected goal';
  const why = !prediction ? 'A recommendation needs the approved AI model.' :
    file.likely_precompressed_container ?
      'This file already looks compressed, so extra lossless savings may be small. The model ranked eligible options for ' + priority + '.' :
      'The model compared eligible algorithms using this file’s measured characteristics and ranked them for ' + priority + '.';
  target.append(
    insightCard('Your file', friendlyType(file.detected_type), size(file.size) + ' uploaded · detected from file content.', 'blue'),
    insightCard('Recommended algorithm', codecName(choice), why, 'violet'),
    insightCard('Possible space saving', saved === null ? 'Estimate unavailable' :
      saved > 0 ? size(saved) + ' less' : saved < 0 ? size(-saved) + ' more' : 'About the same size',
    saved === null ? 'No trustworthy size estimate is available.' :
      'Estimated complete archive: ' + size(estimatedBytes) + '. This is a model prediction, not a measured result.', saved > 0 ? 'mint' : 'gold',
    'Predicted saving is the uploaded file size minus the model’s estimated complete archive size.'),
  );
  if (report) {
    const actual = report.bytes_saved;
    target.append(insightCard('After compression · measured',
      actual > 0 ? size(actual) + ' saved' : actual < 0 ? size(-actual) + ' larger' : 'Same size',
      codecName(report.selected_codec) + ' produced a ' + size(report.archive_bytes) +
      ' complete archive. This is the actual result for your file.' +
      (choice && choice !== report.selected_codec ? ' The chosen compression mode used a different algorithm from the AI recommendation.' : ''),
      'mint'));
  }
}
function renderInsights(report = ui.report) {
  ui.report = report || null;
  const file = ui.analysis;
  renderInsightSummary(file, ui.prediction, report);
  const insight = $('file-intelligence');
  const bytes = $('byte-bars');
  insight.replaceChildren();
  bytes.replaceChildren();
  if (file) {
    insight.append(facts([
      ['Detected format', file.detected_type], ['Source size', size(file.size)],
      ['Feature sample', size(file.sampled_feature_bytes)], ['Entropy', number(file.entropy, 3) + ' bits / byte'],
      ['Printable bytes', number(100 * file.features.printable_fraction) + '%'],
      ['Compressed format detected', file.likely_precompressed_container ? 'Likely' : 'No signature detected'],
    ]), node('p', 'Entropy measures how unpredictable the bytes are. Higher values often leave less room for lossless compression.', 'fine'));
    if (file.prediction_warning) insight.append(node('p', file.prediction_warning, 'notice'));
    const count = file.byte_histogram.reduce((total, value) => total + value, 0);
    bytes.append(node('p', 'Most frequent bytes in the ' + size(count) + ' histogram sample.', 'fine'));
    const observed = file.byte_histogram.map((value, byte) => [byte, value])
      .filter(([, value]) => value > 0).sort((a, b) => b[1] - a[1]);
    observed.slice(0, 12).forEach(([byte, value]) => bar(bytes, '0x' + byte.toString(16).padStart(2, '0'),
      value, observed[0][1], number(value, 0)));
    if (observed.length) {
      const detail = node('details');
      detail.append(node('summary', 'All 256 byte counts'), table(['Byte (hex)', 'Occurrences'],
        file.byte_histogram.map((value, byte) => ['0x' + byte.toString(16).padStart(2, '0'), number(value, 0)])));
      bytes.append(detail);
    }
  } else {
    insight.append(node('p', 'Analysis is available after selecting a file.', 'fine'));
    bytes.append(node('p', 'Frequency counts appear after analysis.', 'fine'));
  }
  const panel = $('ai-inspector');
  const p = ui.prediction;
  panel.replaceChildren();
  if (!p) {
    panel.append(node('p', file ? 'Approved recommendation model unavailable for this analysis.' :
      'Analyze or rank a file to view model outputs.', 'fine'));
  } else {
    panel.append(facts([
      ['Recommended algorithm', codecName(p.recommended_codec)], ['Classification choice', codecName(p.classifier_codec)],
      ['Ranking objective', p.preference || $('preference').value],
    ]));
    if (p.prediction_warning) panel.append(node('p', p.prediction_warning, 'notice'));
    const ranks = p.top_codecs || Object.keys(p.predicted_archive_bytes || {});
    const predictions = section(panel, 'Ranked algorithms', 'Predictions are model estimates. Lower ranking scores indicate a better fit for the chosen objective.');
    predictions.append(table(['Rank / algorithm', 'Est. archive', 'Est. encode', 'Est. decode', 'Uncalibrated probability', 'Rank score'],
      ranks.map((name, index) => [
        String(index + 1) + ' · ' + codecName(name), size(p.predicted_archive_bytes?.[name]),
        milliseconds(p.predicted_encode_ms?.[name] ?? p.estimated_encode_ms_from_neighbors?.[name]),
        milliseconds(p.predicted_decode_ms?.[name]),
        p.classifier_probabilities?.[name] == null ? '—' : number(p.classifier_probabilities[name] * 100, 1) + '%',
        number(p.ranking_scores?.[name], 4),
      ])));
    if (p.classifier_probabilities) {
      const all = node('details');
      all.append(node('summary', 'All classifier outputs'),
        node('p', 'These scores are uncalibrated model probabilities.', 'fine'),
        table(['Algorithm', 'Probability'], Object.entries(p.classifier_probabilities)
          .sort((a, b) => b[1] - a[1]).map(([codec, probability]) => [codecName(codec), number(probability * 100, 1) + '%'])));
      predictions.append(all);
    }
    const groups = section(panel, 'Similar file groups', 'PCA summarizes several file features in fewer coordinates. Clustering groups files with similar features.');
    groups.append(facts([
      ['PCA coordinates', p.pca_coordinates?.map(value => number(value, 3)).join(', ') || 'Unavailable'],
      ['Assigned cluster', p.cluster], ['Distances to clusters', p.cluster_distances?.map(value => number(value, 3)).join(', ') || 'Unavailable'],
    ]));
    const neighbors = section(panel, 'Similar examples', 'The recommendation model also looks up nearby training examples before ranking codecs. This is the nearest-neighbor task.');
    neighbors.append(node('p', 'Its measured examples help estimate encoding time and support the final ranking.', 'fine'));
    const rules = section(panel, 'Matched association rules', 'Rules describe patterns previously observed in training data. They can influence the ranking.');
    if (p.association_rules?.length) {
      rules.append(table(['Observed condition', 'Associated choice', 'Support', 'Confidence'],
        p.association_rules.map(rule => [String(rule.antecedent).replaceAll('_', ' '), codecName(rule.consequent || rule.codec),
          number(rule.support, 3), number(rule.confidence, 3)])));
    } else rules.append(node('p', 'No matching rules were reported.', 'fine'));
  }
  if (report) {
    const comparison = section(panel, 'Measured archive', 'A prediction and measurement are comparable when they refer to the same algorithm.');
    comparison.append(facts([
      ['Measured algorithm', codecName(report.selected_codec)], ['Measured archive', size(report.archive_bytes)],
      ['Predicted algorithm', codecName(report.prediction_codec)], ['Predicted archive', size(report.prediction)],
    ]));
  }
  renderAudio(file?.audio_forecast_preview);
  $('neural-panel').hidden = !ui.neural;
  if (ui.neural) {
    const diagnostic = ui.neural;
    $('neural-inspector').replaceChildren(node('p', diagnostic.adaptive_context, 'fine'), facts([
      ['Architecture', diagnostic.architecture], ['Context bytes', diagnostic.context_length],
      ['Shared decoder', size(diagnostic.shared_decoder_bytes)],
    ]), table(['Byte position', 'Predicted next byte', 'Probability'],
      diagnostic.diagnostic_samples.flatMap(sample => sample.top_next_byte_probabilities.map(value =>
        [sample.position, '0x' + value.byte.toString(16).padStart(2, '0'), number(100 * value.probability) + '%']))));
  }
}
function milliseconds(value) { return Number.isFinite(value) ? number(value, 2) + ' ms' : '—'; }
function renderAudio(preview) {
  $('audio-panel').hidden = !preview?.sample_count;
  const panel = $('audio-forecast');
  panel.replaceChildren();
  if (!preview?.sample_count) return;
  panel.append(node('p', 'Measured preview of the first ' + number(preview.sample_count) + ' PCM samples. Mean absolute prediction error: ' +
    number(preview.preview_mae) + ' PCM units. The model uses previous actual samples.', 'fine'));
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 650 250');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'Actual and predicted PCM samples and prediction residual by sample index');
  const sets = [[preview.actual_samples, '#333aa3', 'Actual'], [preview.predicted_samples, '#9e4d17', 'Predicted'],
    [preview.residual_samples, '#176344', 'Residual']];
  const values = sets.flatMap(([data]) => data);
  const min = Math.min(...values), max = Math.max(...values);
  const span = Math.max(1, max - min);
  const xAxis = document.createElementNS(ns, 'path');
  xAxis.setAttribute('d', 'M58 12V211H635');
  xAxis.setAttribute('fill', 'none');
  xAxis.setAttribute('stroke', '#4d5e7a');
  svg.append(xAxis);
  const label = (text, x, y) => {
    const item = document.createElementNS(ns, 'text');
    item.setAttribute('x', x); item.setAttribute('y', y);
    item.setAttribute('font-size', '13'); item.textContent = text;
    svg.append(item);
  };
  label(number(max, 0), 0, 19); label(number(min, 0), 0, 209);
  label('0', 58, 230); label(String(preview.sample_count - 1), 601, 230); label('Sample index', 278, 246);
  for (const [data, color, name] of sets) {
    const line = document.createElementNS(ns, 'polyline');
    line.setAttribute('fill', 'none');
    line.setAttribute('stroke', color);
    line.setAttribute('stroke-width', '2');
    line.setAttribute('points', data.map((value, index) =>
      (58 + 574 * index / Math.max(1, data.length - 1)) + ',' + (209 - 190 * (value - min) / span)).join(' '));
    const title = document.createElementNS(ns, 'title');
    title.textContent = name;
    line.append(title);
    svg.append(line);
  }
  panel.append(svg, node('p', 'Blue: actual · Orange: predicted · Green: residual. Vertical units are PCM amplitudes.', 'fine'));
}
