'use strict';

// Small, bounded groups use the existing single-file API and archive format.
// Every file is verified independently; no path extraction occurs in the browser.
const batches = {compress: [], restore: []};
const batchElements = {
  compress: {input: 'batch-files', list: 'batch-file-list', start: 'batch-start',
    status: 'batch-status', title: 'batch-compress'},
  restore: {input: 'batch-archives', list: 'batch-archive-list', start: 'batch-restore-start',
    status: 'batch-restore-status', title: 'batch-restore'},
};

function validateBatch(files, kind) {
  if (!files.length) return 'Choose at least one file.';
  if (files.length > 20) return 'Choose at most 20 files at a time.';
  const seen = new Set();
  let total = 0;
  for (const file of files) {
    if (file.size > 8 * MiB) return file.name + ' exceeds the 8 MiB batch limit. Use the single-file workflow.';
    if (kind === 'restore' && !file.name.toLowerCase().endsWith('.omni'))
      return file.name + ' is not an .omni archive.';
    const key = file.name.toLocaleLowerCase();
    if (seen.has(key)) return 'Two selected files have the same name. Choose unique names to avoid download conflicts.';
    seen.add(key);
    total += file.size;
  }
  return total > 32 * MiB ? 'The selected files exceed the 32 MiB batch limit.' : null;
}

function renderBatch(kind) {
  const elements = batchElements[kind];
  const target = $(elements.list);
  target.replaceChildren();
  for (const [index, item] of batches[kind].entries()) {
    const row = node('div', undefined, 'batch-row');
    const label = node('span', item.file.name + ' · ' + size(item.file.size));
    const state = node('span', item.message || 'Ready', 'fine');
    row.append(label, state);
    if (item.state === 'queued' && !ui.busy) {
      const remove = node('button', 'Remove', 'secondary');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove ' + item.file.name);
      remove.addEventListener('click', () => {
        batches[kind].splice(index, 1);
        renderBatch(kind);
      });
      row.append(remove);
    }
    if (item.output) {
      const save = node('button', 'Download ' + (kind === 'compress' ? 'archive' : 'file'), 'secondary');
      save.type = 'button';
      save.addEventListener('click', () => download(item.output, item.outputName));
      row.append(save);
    }
    target.append(row);
  }
  $(elements.start).disabled = ui.busy || !batches[kind].some(item => item.state === 'queued');
}

function chooseBatch(kind, files) {
  const error = validateBatch(files, kind);
  if (error) {
    batches[kind] = [];
    status(batchElements[kind].status, error, 'error');
  } else {
    batches[kind] = files.map(file => ({file, state: 'queued', message: 'Ready'}));
    status(batchElements[kind].status,
      files.length + ' files selected · ' + size(files.reduce((sum, file) => sum + file.size, 0)) + '.');
  }
  renderBatch(kind);
}

for (const kind of ['compress', 'restore']) {
  const elements = batchElements[kind];
  $(elements.input).addEventListener('change', () =>
    chooseBatch(kind, [...$(elements.input).files]));
  const section = $(elements.title);
  section.addEventListener('dragover', event => event.preventDefault());
  section.addEventListener('drop', event => {
    event.preventDefault();
    if (ui.busy) return;
    if ([...event.dataTransfer.items].some(item => item.webkitGetAsEntry?.()?.isDirectory)) {
      status(elements.status, 'Folder paths cannot be preserved in separate archives yet. Choose files individually.', 'error');
      return;
    }
    chooseBatch(kind, [...event.dataTransfer.files]);
  });
}

async function processBatch(kind) {
  const items = batches[kind];
  const elements = batchElements[kind];
  const mode = document.querySelector('input[name=mode]:checked').value;
  let completed = 0;
  let restoredTotal = 0;
  const restoredNames = new Set();
  for (const [index, item] of items.entries()) {
    item.state = 'running';
    item.message = 'Processing ' + (index + 1) + ' of ' + items.length;
    renderBatch(kind);
    try {
      if (kind === 'compress') {
        const response = await post('/api/v1/compress', item.file,
          {codec: 'auto', mode, compare_zip: false}, 'compress');
        const report = JSON.parse(response.headers.get('X-Omni-Report'));
        const archive = new File([await response.blob()], item.file.name + '.omni',
          {type: 'application/octet-stream'});
        if (archive.size !== report.archive_bytes) throw new Error('Incomplete archive response.');
        const check = await (await post('/api/v1/verify', archive, {}, 'compress')).json();
        if (!check.valid) throw new Error('Archive integrity check failed.');
        const restored = await post('/api/v1/decompress', archive, {}, 'compress');
        if (restored.headers.get('X-Omni-SHA256') !== await hash(item.file) ||
            await hash(await restored.blob()) !== await hash(item.file))
          throw new Error('Recovered bytes differ from the selected file.');
        item.output = archive;
        item.outputName = archive.name;
        item.message = 'Verified · ' + size(archive.size) + ' · ' + codecName(report.selected_codec);
      } else {
        const info = await peekArchive(item.file);
        if (info.original_size > 8 * MiB) throw new Error('Restored file exceeds the 8 MiB batch limit.');
        const nameKey = info.filename.toLocaleLowerCase();
        if (restoredNames.has(nameKey)) throw new Error('Another archive restores the same filename. Choose unique outputs.');
        if (restoredTotal + info.original_size > 32 * MiB)
          throw new Error('Restored batch would exceed the 32 MiB aggregate limit.');
        const check = await (await post('/api/v1/verify', item.file, {}, 'restore')).json();
        if (!check.valid || check.archive.original_sha256 !== info.original_sha256)
          throw new Error('Archive integrity check failed.');
        const restored = await post('/api/v1/decompress', item.file, {}, 'restore');
        const blob = await restored.blob();
        if (blob.size !== info.original_size || await hash(blob) !== info.original_sha256)
          throw new Error('Recovered bytes differ from the archive checksum.');
        item.output = blob;
        item.outputName = info.filename;
        item.message = 'Verified · ' + size(blob.size);
        restoredTotal += blob.size;
        restoredNames.add(nameKey);
      }
      item.state = 'completed';
      completed++;
    } catch (error) {
      item.state = 'failed';
      item.message = 'Failed: ' + error.message;
    }
    renderBatch(kind);
    status(elements.status, completed + ' of ' + items.length + ' completed' +
      (index + 1 === items.length ? '. Use each Download button to save the results.' : '…'),
      completed === items.length ? 'complete' : '');
  }
}

$('batch-start').addEventListener('click', () => run('batch-status', () => processBatch('compress')));
$('batch-restore-start').addEventListener('click', () =>
  run('batch-restore-status', () => processBatch('restore')));
