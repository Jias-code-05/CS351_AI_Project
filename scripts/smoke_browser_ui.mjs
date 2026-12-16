import { spawn } from 'node:child_process';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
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
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject, method }));
}
async function evaluate(expression) {
  let response;
  try { response = await command('Runtime.evaluate', {
    expression, awaitPromise: true, returnByValue: true,
  }); } catch (error) { throw new Error(error.message + ' while evaluating ' + expression.slice(0, 120)); }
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
    if (message.error) callback.reject(new Error(callback.method + ': ' + message.error.message));
    else callback.resolve(message.result);
  });

  await command('Page.enable');
  const evidence = resolve(process.env.OMNI_BROWSER_EVIDENCE || '.test-hci-evidence');
  await mkdir(evidence, { recursive: true });
  const downloads = resolve('.test-hci-downloads', 'run-' + process.pid + '-' + Date.now());
  await mkdir(downloads, { recursive: true });
  await command('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads });
  async function capture(name, width, height, full = false) {
    await command('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    await command('Emulation.setPageScaleFactor', { pageScaleFactor: 1 });
    await evaluate('document.activeElement?.blur(); true');
    await sleep(200);
    const shot = await command('Page.captureScreenshot', { format: 'png', captureBeyondViewport: full });
    await writeFile(resolve(evidence, name + '.png'), Buffer.from(shot.data, 'base64'));
  }

  if (process.env.OMNI_BASELINE_URL) {
    await command('Page.navigate', { url: process.env.OMNI_BASELINE_URL });
    await waitFor('baseline', "document.querySelector('main')?.innerText.includes('Source file')");
    await capture('before-desktop', 1440, 960);
    await capture('before-mobile', 390, 844);
    await command('Page.navigate', { url: base + '/ui' });
  }
  await waitFor('redesigned UI', "document.querySelector('[data-view=overview] h1')?.textContent === 'Overview'");
  await waitFor('responsive stylesheet', "getComputedStyle(document.body).display === 'grid'");
  const putFile = async (id, fileExpression) => evaluate(
    "(() => { const input=document.getElementById(" + JSON.stringify(id) + "); const transfer=new DataTransfer();" +
    "transfer.items.add(" + fileExpression + "); input.files=transfer.files;" +
    "input.dispatchEvent(new Event('change',{bubbles:true})); })()");
  async function nav(view) {
    await evaluate("location.hash = " + JSON.stringify(view));
    await waitFor(view, "document.querySelector('[data-view=" + view + "]')?.hidden === false");
  }
  async function click(id) {
    const expr = "document.getElementById(" + JSON.stringify(id) + ")";
    await waitFor(id + ' enabled', expr + ' && !' + expr + '.disabled');
    await evaluate(expr + '.click()');
  }
  const includes = (id, value) => "document.getElementById(" + JSON.stringify(id) +
    ")?.textContent.includes(" + JSON.stringify(value) + ")";
  await capture('after-overview-desktop', 1440, 960);
  await capture('after-overview-mobile', 390, 844);
  await nav('compress');
  if (await evaluate("document.documentElement.scrollWidth > innerWidth")) throw new Error('Mobile view overflows');
  await capture('after-compress-mobile', 390, 844);
  await capture('after-compress-desktop', 1440, 960);
  await evaluate("document.querySelector('.skip').focus()");
  await command('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  await command('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  await waitFor('keyboard skip link', "document.activeElement?.id === 'content'");

  const small = "new File(['OmniCompress browser smoke.\\n'.repeat(180)], 'browser-smoke.txt', {type:'text/plain'})";
  await putFile('source', small);
  const ready = await evaluate("document.getElementById('service').textContent.includes('AI model ready')");
  if (!ready) await evaluate("document.querySelector('input[value=fast]').checked = true");
  await click('compress');
  await waitFor('archive ready', includes('source-result', 'Archive ready'));
  await waitFor('measured result', includes('compression-report', 'Original bytes verified'));
  await capture('after-result-desktop', 1440, 960);
  await click('result-verify');
  await waitFor('verified archive', includes('archive-result', 'Verified browser-smoke.txt'));
  await click('restore');
  await waitFor('restored archive', includes('archive-result', 'Verified and downloaded'));
  const expectedDownload = Buffer.from('OmniCompress browser smoke.\n'.repeat(180));
  let actualDownload = null;
  for (let attempt = 0; attempt < 50; attempt++) {
    try { actualDownload = await readFile(resolve(downloads, 'browser-smoke.txt')); break; }
    catch { await sleep(100); }
  }
  if (!actualDownload?.equals(expectedDownload)) throw new Error('The browser did not write the exact restored file');
  await nav('compress');
  await evaluate("(() => { const t=new DataTransfer(); t.items.add(new File(['Batch alpha\\n'.repeat(40)], 'batch-alpha.txt')); t.items.add(new File(['Batch beta\\n'.repeat(35)], 'batch-beta.txt')); t.items.add(new File(['Remove me'], 'remove-me.txt')); const e=document.getElementById('batch-files'); e.files=t.files; e.dispatchEvent(new Event('change',{bubbles:true})); })()");
  await evaluate("document.querySelectorAll('#batch-file-list .batch-row button')[2].click()");
  if (!await evaluate("batches.compress.length === 2")) throw new Error('Removing a selected batch file failed');
  await click('batch-start');
  await waitFor('two exact batch archives', includes('batch-status', '2 of 2 completed'));
  if (!await evaluate("batches.compress.every(item => item.state==='completed' && item.output?.size > 0)"))
    throw new Error('Batch compression did not verify both archives');
  await evaluate("document.getElementById('batch-compress').scrollIntoView({block:'center'})");
  await capture('after-batch-compress-desktop', 1440, 960);
  await capture('after-batch-compress-mobile', 390, 844, true);
  if (await evaluate("document.documentElement.scrollWidth > innerWidth")) throw new Error('Multi-file compression overflows mobile width');
  await evaluate("document.querySelector('#batch-file-list .batch-row button').click()");
  let batchArchive = null;
  for (let attempt = 0; attempt < 50; attempt++) {
    try { batchArchive = await readFile(resolve(downloads, 'batch-alpha.txt.omni')); break; }
    catch { await sleep(100); }
  }
  if (!batchArchive?.length) throw new Error('Batch archive was not downloaded');
  await nav('restore');
  await evaluate("(() => { const t=new DataTransfer(); t.items.add(batches.compress[0].output); const e=document.getElementById('batch-archives'); e.files=t.files; e.dispatchEvent(new Event('change',{bubbles:true})); })()");
  await click('batch-restore-start');
  await waitFor('exact batch restore', includes('batch-restore-status', '1 of 1 completed'));
  await evaluate("document.querySelector('#batch-archive-list .batch-row button').click()");
  let batchRestored = null;
  for (let attempt = 0; attempt < 50; attempt++) {
    try { batchRestored = await readFile(resolve(downloads, 'batch-alpha.txt')); break; }
    catch { await sleep(100); }
  }
  if (!batchRestored?.equals(Buffer.from('Batch alpha\n'.repeat(40))))
    throw new Error('Batch restore did not download the exact source bytes');
  await evaluate("document.getElementById('batch-restore').scrollIntoView({block:'center'})");
  await capture('after-batch-restore-desktop', 1440, 960);
  await capture('after-batch-restore-mobile', 390, 844, true);
  if (await evaluate("document.documentElement.scrollWidth > innerWidth")) throw new Error('Multi-file restoration overflows mobile width');
  await putFile('archive', "new File(['invalid archive'], 'corrupt.omni')");
  await waitFor('invalid archive error', "document.getElementById('archive-result').dataset.tone === 'error'");
  let wordDocument = false;
  if (process.env.OMNI_BROWSER_DOCX_PATH) {
    const documentBytes = await readFile(resolve(process.env.OMNI_BROWSER_DOCX_PATH));
    await nav('compress');
    await putFile('source', "new File([Uint8Array.from(atob('" + documentBytes.toString('base64') +
      "'), c => c.charCodeAt(0))], 'derived.docx')");
    await click('analyze');
    await waitFor('Word recognition', includes('file-intelligence', 'wordprocessingml'));
    await nav('compress');
    await evaluate("document.getElementById('advanced').open=true; document.getElementById('manual').click(); document.getElementById('codec').value='gzip'; document.getElementById('compare-zip').checked=true; true");
    await click('compress');
    await waitFor('manual Word archive', includes('compression-report', 'Gzip'));
    if (!await evaluate(includes('compression-report', 'ZIP comparison'))) throw new Error('Word ZIP comparison missing');
    await click('result-restore');
    await click('restore');
    await waitFor('Word restored', includes('archive-result', 'Verified and downloaded derived.docx'));
    let recovered = null;
    for (let attempt = 0; attempt < 50; attempt++) {
      try { recovered = await readFile(resolve(downloads, 'derived.docx')); break; }
      catch { await sleep(100); }
    }
    if (!recovered?.equals(documentBytes)) throw new Error('Manual Word archive did not restore exact bytes in Edge');
    wordDocument = true;
  }
  await nav('compress');
  await putFile('source', small);
  await evaluate("document.querySelector('input[value=maximum]').click(); document.getElementById('compare-zip').checked=true");
  await click('compress');
  await waitFor('maximum result', includes('compression-report', 'Measured algorithm'));
  if (!await evaluate(includes('compression-report', 'ZIP comparison'))) throw new Error('Missing ZIP comparison');
  await nav('insights');
  await click('insight-analyze');
  await waitFor('file characteristics', includes('file-intelligence', 'Entropy'));
  let recommendations = false;
  if (ready) {
    await click('recommend');
    await waitFor('real recommendation', includes('insight-status', 'Ranking updated'));
    recommendations = await evaluate(includes('ai-inspector', 'Assigned cluster'));
    if (!recommendations) throw new Error('Missing model explanations');
  }
  if (await evaluate("document.getElementById('ai-method').open")) throw new Error('AI method should be closed by default');
  if (!await evaluate(includes('insight-summary', 'Possible space saving'))) throw new Error('Missing plain-language estimate');
  await capture('after-insights-desktop', 1440, 960);
  await capture('after-insights-mobile', 390, 844, true);
  if (await evaluate("document.documentElement.scrollWidth > innerWidth")) throw new Error('AI Insights overflows mobile width');
  if (ready) {
    await evaluate("document.getElementById('neural-studio').open=true; document.getElementById('neural-studio').scrollIntoView({block:'start'})");
    if (!await evaluate("document.getElementById('neural-studio-content').textContent.includes('parameters') && document.getElementById('neural-studio-content').textContent.includes('Recorded training history')"))
      throw new Error('Neural studio is missing verified architecture or reported training history');
    await capture('after-neural-studio-desktop', 1440, 960);
    await capture('after-neural-studio-mobile', 390, 844, true);
    if (await evaluate("document.documentElement.scrollWidth > innerWidth")) throw new Error('Neural studio overflows mobile width');
    await evaluate("document.getElementById('neural-studio').open=false");
  }
  await evaluate("document.getElementById('ai-method').open = true");
  const sevenTasks = await evaluate("['Classification choice','Est. archive','PCA coordinates','Assigned cluster','Similar examples','Matched association rules','Ranked algorithms'].every(text => document.getElementById('ai-method').textContent.includes(text))");
  if (ready && !sevenTasks) throw new Error('Advanced AI details omit a model task');
  await evaluate("document.getElementById('ai-method').open = false");
  const availableCodecs = await evaluate("Array.from(document.getElementById('codec').options,x=>x.value)");
  let neural = false;
  const neuralCodec = availableCodecs.find(codec => codec.startsWith('text_neural_adaptive_'));
  if (neuralCodec) {
    await nav('compress');
    await evaluate("document.getElementById('advanced').open=true; document.getElementById('manual').click(); " +
      "document.getElementById('codec').value=" + JSON.stringify(neuralCodec));
    await click('compress');
    await waitFor('manual neural output', includes('compression-report', 'Adaptive neural text'));
    await nav('insights');
    neural = await evaluate("!document.getElementById('neural-panel').hidden");
    if (!neural) throw new Error('Missing real next-byte diagnostic');
  }
  await nav('experiments');
  await waitFor('research overview', "document.querySelectorAll('#experiment-cards .experiment-card').length > 0");
  if (!await evaluate("document.getElementById('experiment-detail-view').hidden")) throw new Error('Experiment chart should be closed by default');
  await capture('after-experiments-desktop', 1440, 960);
  await capture('after-experiments-mobile', 390, 844, true);
  if (await evaluate("document.documentElement.scrollWidth > innerWidth")) throw new Error('Experiments overflows mobile width');
  await evaluate("document.querySelector('#experiment-cards .experiment-open').click()");
  await waitFor('published experiment', "document.querySelector('#experiment-detail img')");
  await capture('after-experiment-detail-desktop', 1440, 960);
  await evaluate("document.getElementById('experiment-select').value='E11'; document.getElementById('experiment-select').dispatchEvent(new Event('change'))");
  await waitFor('measured E11', "document.querySelectorAll('#experiment-detail .measured-chart .bar').length === 2");
  await capture('after-e11-local-deployment-desktop', 1440, 960);
  await evaluate("document.getElementById('experiment-select').value='E16'; document.getElementById('experiment-select').dispatchEvent(new Event('change'))");
  await waitFor('practical comparison chart', "document.querySelectorAll('#experiment-detail .measured-chart .bar').length === 10");
  await capture('after-practical-study-desktop', 1440, 960);
  await evaluate("document.getElementById('experiment-select').value='E13'; document.getElementById('experiment-select').dispatchEvent(new Event('change'))");
  await waitFor('recovery chart', "document.querySelectorAll('#experiment-detail .measured-chart .bar').length === 2");
  await nav('mlops');
  await waitFor('Prefect status outcome', "!document.getElementById('load-workflows').disabled");
  if (await evaluate("document.getElementById('mlops-advanced').open")) throw new Error('MLOps advanced details should be closed by default');
  if (!await evaluate(includes('mlops-summary', 'Email notifications'))) throw new Error('Missing delivery status');
  await capture('after-mlops-desktop', 1440, 960);
  await capture('after-mlops-mobile', 390, 844, true);
  if (await evaluate("document.documentElement.scrollWidth > innerWidth")) throw new Error('MLOps overflows mobile width');
  await evaluate("document.getElementById('mlops-advanced').open = true");
  if (!await evaluate(includes('model-status', 'Approved optimizer'))) throw new Error('Advanced model details are unavailable');
  await evaluate("document.getElementById('mlops-advanced').open = false");
  const prefect = await evaluate("document.getElementById('workflow-result').textContent");
  if (!/latest \d+ workflows|not configured|unavailable|failed|could not be read/i.test(prefect)) throw new Error('Missing Prefect result');
  await nav('compress');
  await evaluate("window.__savedBytes = 0; Object.defineProperty(window, 'showSaveFilePicker', { configurable: true, value: async () => ({" +
    "createWritable: async () => ({write: async chunk => { window.__savedBytes += chunk.byteLength; }, close: async () => {}, abort: async () => {} })" +
    "}) }); true;");
  await putFile('source', "new File([new Uint8Array(9*1024*1024).fill(199)], 'large.bin')");
  await evaluate("document.querySelector('input[value=fast]').click()");
  await click('compress');
  await waitFor('stream completed', includes('source-result', 'Archive saved'));
  const streamed = await evaluate("window.__savedBytes");
  if (!(streamed > 0)) throw new Error('No bytes reached the counted browser writer');
  await putFile('source', "new File([(() => { const bytes=new Uint8Array(44+128), v=new DataView(bytes.buffer);" +
    "const s=(o,t)=>[...t].forEach((c,i)=>bytes[o+i]=c.charCodeAt(0)); s(0,'RIFF');v.setUint32(4,bytes.length-8,true);" +
    "s(8,'WAVE');s(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);" +
    "v.setUint32(24,8000,true);v.setUint32(28,16000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);" +
    "s(36,'data');v.setUint32(40,128,true);for(let i=0;i<64;i++)v.setInt16(44+i*2, i*16,true);return bytes;})()], 'forecast.wav')");
  await nav('insights');
  await click('insight-analyze');
  await waitFor('supported WAV analyzed', includes('file-intelligence', 'audio/wav'));
  const forecasts = await evaluate("document.querySelectorAll('#audio-forecast svg polyline').length");
  if (forecasts && forecasts !== 3) throw new Error('Incomplete forecast chart');
  console.log(JSON.stringify({ready, normal: true, maximum: true, restored: true, browserDownloadBytes: actualDownload.length, wordDocument, corruptArchive: true,
    recommendations, neural, prefect, sevenTasks, streamedBytes: streamed, measuredAudioSeries: forecasts,
    keyboard: true, responsive: true}));
} finally {
  ws?.close();
  child.kill();
}
