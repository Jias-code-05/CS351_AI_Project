import { spawn } from 'node:child_process';
import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';

const edge = process.env.OMNI_BROWSER_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const base = process.env.OMNI_BASE_URL || 'http://127.0.0.1:8000';
const port = 19223;
const profile = resolve('.test-browser-interaction');
await mkdir(profile, { recursive: true });
const child = spawn(edge, [
  '--headless=new', '--disable-gpu', '--disable-extensions', '--no-first-run',
  '--remote-allow-origins=*', `--remote-debugging-port=${port}`,
  `--user-data-dir=${profile}`, `${base}/ui`,
], { stdio: 'ignore', windowsHide: true });

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
let ws;
let nextId = 1;
const pending = new Map();
async function command(method, params = {}) {
  const id = nextId++;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
}
async function evaluate(expression) {
  const response = await command('Runtime.evaluate', {
    expression, awaitPromise: true, returnByValue: true,
  });
  if (response.exceptionDetails) throw new Error(response.exceptionDetails.text);
  return response.result.value;
}
async function waitFor(label, expression, timeout = 20000) {
  const until = Date.now() + timeout;
  while (Date.now() < until) {
    const value = await evaluate(expression);
    if (value) return value;
    await sleep(100);
  }
  throw new Error(`Timed out waiting for ${label}`);
}
async function clickAndWait(button, result, predicate) {
  await evaluate(`document.getElementById(${JSON.stringify(result)}).className = ''; document.getElementById(${JSON.stringify(button)}).click();`);
  const value = await waitFor(button, `(() => { const e=document.getElementById(${JSON.stringify(result)}); return ['ok','error'].includes(e.className) ? { className:e.className, text:e.textContent } : null; })()`);
  if (value.className !== 'ok' || !predicate(value.text)) throw new Error(`${button}: ${value.text.slice(0, 400)}`);
  return value.text;
}

try {
  let target;
  for (let i = 0; i < 100; i++) {
    try {
      const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      target = pages.find(page => page.type === 'page' && page.url.startsWith(base));
      if (target) break;
    } catch { /* browser starting */ }
    await sleep(100);
  }
  if (!target) throw new Error('Edge DevTools page unavailable');
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (!message.id) return;
    const callback = pending.get(message.id);
    if (!callback) return;
    pending.delete(message.id);
    if (message.error) callback.reject(new Error(message.error.message));
    else callback.resolve(message.result);
  });
  await command('Page.reload', { ignoreCache: true });
  await waitFor('ready UI', "document.getElementById('mode') && document.getElementById('service')?.textContent.includes('Model ready')");
  await evaluate(`(() => { const input=document.getElementById('source'); const transfer=new DataTransfer(); transfer.items.add(new File(['OmniCompress browser interaction smoke.\\n'], 'browser-smoke.txt', {type:'text/plain'})); input.files=transfer.files; input.dispatchEvent(new Event('change', {bubbles:true})); })()`);
  const analysis = await clickAndWait('analyze', 'source-result', text => text.includes('eligible_codecs'));
  const recommendation = await clickAndWait('recommend', 'source-result', text => text.includes('recommended_codec'));
  const inferenceEvents = await evaluate("document.getElementById('job-events').textContent");
  if (!['pca_transform', 'cluster_assignment', 'classification', 'regression',
        'association_rules', 'recommendation_ranking'].every(stage => inferenceEvents.includes(stage))) {
    throw new Error('live monitor lacks executed inference stages');
  }
  const compression = await clickAndWait('compress', 'source-result', text => text.includes('Archive ready:'));
  const compressionEvents = await evaluate("document.getElementById('job-events').textContent");
  if (!compressionEvents.includes('compression_and_archive_assembly') ||
      !compressionEvents.includes('decompression_and_integrity_verification')) {
    throw new Error('live monitor lacks executed compression and integrity stages');
  }
  const verification = await clickAndWait('verify', 'archive-result', text => text.includes('original_sha256'));
  const restoration = await clickAndWait('restore', 'archive-result', text => text.includes('Verified and downloaded:'));
  const experiments = await clickAndWait('load-experiments', 'experiments-result', text => text.includes('model_sha256'));
  const workflows = await clickAndWait('load-workflows', 'workflow-result', text => text.includes('"status": "available"'));
  await evaluate(`(() => {
    window.__savedBytes = 0;
    Object.defineProperty(window, 'showSaveFilePicker', { configurable: true, value: async () => ({
      createWritable: async () => ({
        write: async chunk => { window.__savedBytes += chunk.byteLength; },
        close: async () => {}, abort: async () => {},
      }),
    }) });
    const input = document.getElementById('source');
    const transfer = new DataTransfer();
    const bytes = new Uint8Array(9 * 1024 * 1024);
    let state = 351;
    for (let index = 0; index < bytes.length; index++) {
      state ^= state << 13; state ^= state >>> 17; state ^= state << 5;
      bytes[index] = state & 255;
    }
    transfer.items.add(new File([bytes], 'browser-large.bin'));
    input.files = transfer.files;
    input.dispatchEvent(new Event('change', { bubbles: true }));
    document.getElementById('mode').value = 'fast';
  })()`);
  const large = await clickAndWait('compress', 'source-result', text => text.includes('Archive ready: browser-large.bin.omni'));
  const largeState = await evaluate(`({ saved: window.__savedBytes,
    archive: document.getElementById('archive-result').textContent,
    stages: document.getElementById('job-events').textContent })`);
  const match = large.match(/Size: (\d+) bytes/);
  if (!match || largeState.saved !== Number(match[1]) ||
      !largeState.archive.includes('Select it below') ||
      !largeState.stages.includes('compression_progress')) {
    throw new Error(`large browser stream mismatch: ${JSON.stringify(largeState).slice(0, 400)}`);
  }
  await evaluate("document.getElementById('mode').value = 'maximum'");
  const maximum = await clickAndWait('compress', 'source-result', text => text.includes('Archive ready: browser-large.bin.omni'));
  const maxReport = await evaluate("document.getElementById('compression-report').textContent");
  if (!maxReport.includes('Mode: maximum') || !maxReport.includes('Measured trials:')) {
    throw new Error('large-file maximum mode did not show measured trials');
  }
  await evaluate(`(() => {
    const bytes = new Uint8Array(44 + 64 * 2);
    const view = new DataView(bytes.buffer);
    const ascii = (offset, text) => [...text].forEach((letter, index) => { bytes[offset + index] = letter.charCodeAt(0); });
    ascii(0, 'RIFF'); view.setUint32(4, bytes.length - 8, true); ascii(8, 'WAVE');
    ascii(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
    view.setUint16(22, 1, true); view.setUint32(24, 8000, true);
    view.setUint32(28, 16000, true); view.setUint16(32, 2, true);
    view.setUint16(34, 16, true); ascii(36, 'data'); view.setUint32(40, 128, true);
    for (let index = 0; index < 64; index++) view.setInt16(44 + 2 * index, index, true);
    const input = document.getElementById('source');
    const transfer = new DataTransfer();
    transfer.items.add(new File([bytes], 'forecast-smoke.wav', { type: 'audio/wav' }));
    input.files = transfer.files;
    input.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  await clickAndWait('analyze', 'source-result', text => text.includes('audio_forecast_preview'));
  const audioPreview = await evaluate(`({ lines: document.querySelectorAll('#audio-forecast svg polyline').length,
    text: document.getElementById('audio-forecast').textContent,
    stages: document.getElementById('job-events').textContent })`);
  if (audioPreview.lines !== 3 || !audioPreview.text.includes('Preview MAE') ||
      !audioPreview.stages.includes('audio_time_series: completed')) {
    throw new Error(`audio forecast visualization missing: ${JSON.stringify(audioPreview).slice(0, 400)}`);
  }
  console.log(JSON.stringify({ browser: 'Edge', ready: true, analyzed: !!analysis, recommended: !!recommendation, compressed: compression.split('\n')[0], verified: !!verification, restored: restoration.split('\n')[0], experiments: !!experiments, workflows: !!workflows, large_streamed_save_bytes: largeState.saved, large_maximum: !!maximum, audio_forecast_chart: true }));
} finally {
  ws?.close();
  child.kill();
}
