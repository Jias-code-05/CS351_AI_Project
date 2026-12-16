'use strict';

const experiments = [
  ['E01', 'Compression algorithms', 'Overall archive size', 'Which codecs produce the smallest complete archives across media?', 'Compare archive size ratios across the existing integrated codec measurements.', 'Real multimedia pilot and its held-out partitions.', 'Median ratios summarize the measured cases. Choose a codec by file and storage goal.', 'A small source-partitioned pilot with bounded candidate choices.', 'run_experiments', ['e01-archive-ratio.svg']],
  ['E02', 'Compression algorithms', 'Learned text and traditional codecs', 'Can trained statistical text codecs beat traditional codecs?', 'Compare complete archive ratios for eligible text files.', 'Pilot text sources, with split labels preserved.', 'Smaller ratios indicate smaller archives for the same input.', 'Results depend on text genre, source and model overhead.', 'run_experiments', ['e02-text-ratio.svg']],
  ['E03', 'Learned and neural compression', 'Learned audio', 'Does a trained audio predictor improve forecasting and archive sizes?', 'Compare persistence, trained forecasts, and corresponding archive outcomes.', 'Supported mono PCM audio from the pilot.', 'Lower MAE means smaller prediction errors on the measured audio.', 'The predictor and diagnostics cover supported PCM only.', 'run_experiments', ['e03-audio-forecast.svg', 'e03-audio-signal.svg']],
  ['E04', 'Classification and regression', 'Codec classification', 'How well can the classifier identify a codec from file features?', 'Compare held-out accuracy, macro F1 and confusion matrices.', 'Validation and test files from independent source groups.', 'Macro F1 gives each class equal weight even when counts differ.', 'Small and imbalanced classes constrain generalization.', 'run_model_comparisons', ['e04-classifier-accuracy.svg', 'e04-confusion.svg']],
  ['E05', 'Classification and regression', 'Size and timing regression', 'How closely do predicted sizes and times match measurements?', 'Compare size, encoding and decoding error against regression baselines.', 'Measured source/codec combinations in the pilot.', 'Lower error is better. Time measurements are sensitive to the host.', 'Prediction errors depend on platform and file mix.', 'run_model_comparisons', ['e05-size-mae.svg', 'e05-size-scatter.svg']],
  ['E06', 'PCA and clustering', 'PCA ablation', 'How do original features and PCA affect the optimizer?', 'Compare original, PCA and combined feature configurations.', 'Integrated pilot experiment cases.', 'Compare the reported outputs across configurations on the same cases.', 'Exploratory comparisons on the existing pilot.', 'run_ablations', ['e06-pca-ablation.svg']],
  ['E07', 'PCA and clustering', 'Cluster contribution', 'Does clustering contribute useful information?', 'Compare cluster quality, memberships and an ablation without clustering.', 'Optimizer cases from the integrated pilot.', 'Distances describe similarity in the representation used for clustering.', 'Clusters are exploratory and may change with data.', 'run_ablations', ['e07-cluster-ablation.svg', 'e07-clusters.svg']],
  ['E08', 'Recommendation and association', 'Recommendation ranking', 'Does the ranking recover measured good choices?', 'Compare rank and regret measures by objective and split.', 'Pilot validation and held-out cases with measured eligible codecs.', 'Lower regret means the chosen archive is nearer the measured best.', 'The tested choices bound the comparison.', 'run_recommendation_experiments', ['e08-size-regret.svg']],
  ['E09', 'Recommendation and association', 'Association rule ablation', 'How often do mined rules affect the recommendation?', 'Compare the full ranker against the same ranker with rules omitted.', 'Reported validation set and mined training rules.', 'Coverage and changed top choices describe different aspects of rule impact.', 'Rules capture relationships in this sample.', 'run_recommendation_experiments', ['e09-rule-ablation.svg']],
  ['E10', 'Data drift and quality gates', 'Drift and publication gates', 'Does the gate respond to a controlled distribution shift?', 'Compare unshifted features, a controlled shift, and the recorded gate.', 'Integrated pilot and a controlled five-feature shift.', 'The gate records which candidates pass the configured checks.', 'Controlled shifts do not represent all live drift.', 'run_ablations', ['e10-drift.svg']],
  ['E11', 'CI/CD and deployment', 'CI/CD or deployment measurement', 'What measured operational evidence is available for E11?', 'Execute the separately approved measurement protocol and attach its evidence.', 'Pending measured runs.', 'No measurements published.', 'Requires the appropriate service and authorized execution.', null, []],
  ['E12', 'Prefect reliability and recovery', 'Prefect retries and gates', 'How does orchestration handle transient and validation failures?', 'Compare runs with and without retry, and a publication gate failure.', 'A bounded operational smoke exercise.', 'Review task attempts and publication outcomes separately from notification delivery.', 'Local hooks do not demonstrate external receipt.', 'run_prefect_reliability', ['e12-retry-attempts.svg']],
  ['E13', 'Prefect reliability and recovery', 'Decoder recovery', 'Can historical archives be recovered after decoder backup and restore?', 'Restore saved decoder artifacts in a fresh process and verify archived bytes.', 'Saved text and audio decoder recovery cases.', 'The report records byte checks and rejection of corrupt input.', 'Coverage is scoped to the tested archives and decoder versions.', 'run_decoder_recovery', []],
  ['E14', 'Service performance', 'Service latency', 'How long do the measured API operations take?', 'Measure startup, model load, request latency and sequential throughput.', 'Pilot media categories served by the recorded transport.', 'Compare times only under similar host and transport conditions.', 'Warm requests and the host configuration affect results.', 'run_latency', ['e14-recommend-latency.svg', 'e14-compress-latency.svg']],
  ['E15', 'Learned and neural compression', 'Independent neural text pilot', 'How do fixed and adaptive neural codecs compare on independent text excerpts?', 'Encode and restore bounded UTF-8 excerpts with eight codecs and compare complete archives.', 'Three held-out books and one held-out manpage excerpt.', 'Archive totals and timing quantify savings and computational cost.', 'The bounded sample and shared decoder overhead constrain broader claims.', 'run_neural_pilot', ['e15-archive-ratio.svg']],
  ['E16', 'Service performance', 'Practical size and scalability', 'When does the measured candidate shortlist beat ZIP?', 'Compare complete archives and measure byte-exact v3 streams.', 'Five held-out or derived items and recorded scalability fixtures.', 'Metadata and independent frames contribute measurable overhead. Inspect the actual archive totals.', 'The reported screen recording is outside this measured set.', 'run_e16', []],
];
const reportData = {data: null, plotPrefix: '/api/v1/evidence/plots/'};
async function getJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error('Service returned HTTP ' + response.status + '.');
  return response.json();
}
function experimentChoices() {
  const group = $('experiment-group');
  group.replaceChildren(new Option('All categories', ''), ...[...new Set(experiments.map(row => row[1]))]
    .map(value => new Option(value, value)));
  listExperiments();
}
function listExperiments() {
  const group = $('experiment-group').value;
  const current = $('experiment-select').value;
  const rows = experiments.filter(row => !group || row[1] === group);
  $('experiment-select').replaceChildren(...rows.map(row => new Option(row[0] + ' · ' + row[2], row[0])));
  if (rows.some(row => row[0] === current)) $('experiment-select').value = current;
  showExperiment();
}
$('experiment-group').addEventListener('change', listExperiments);
$('experiment-select').addEventListener('change', showExperiment);
$('load-experiments').addEventListener('click', loadExperiments);
async function loadExperiments() {
  ui.loadedExperiments = true;
  $('load-experiments').disabled = true;
  status('experiments-result', 'Loading measured evidence…');
  try {
    const [live, published] = await Promise.allSettled([getJson('/api/v1/experiments'), getJson('/api/v1/evidence')]);
    const current = live.status === 'fulfilled' ? live.value : null;
    const reference = published.status === 'fulfilled' ? published.value : null;
    const useLive = Boolean(current?.published_experiments);
    const data = useLive ? current : reference || current;
    reportData.data = data?.published_experiments || null;
    reportData.plotPrefix = useLive ? '/api/v1/experiment-plots/' : '/api/v1/evidence/plots/';
    if (!data) throw new Error('Measured evidence could not be loaded. Try refreshing the evidence.');
    const e16 = reportData.data?.E16;
    status('experiments-result', (useLive ? 'Measurements for the approved model.' : 'Committed Phase 4.5 evidence.') +
      ' E11 is pending.' + (e16 ? ' E16 compares ' + e16.sources.length + ' inputs against ZIP.' : ''));
    showExperiment();
  } catch (error) { status('experiments-result', error.message, 'error'); }
  finally { $('load-experiments').disabled = false; }
}
function flattenSummary(data, prefix = '', level = 0) {
  if (!data || typeof data !== 'object' || level >= 5) return [];
  const pairs = [];
  for (const [key, value] of Object.entries(data)) {
    if (key.includes('sha256') || key === 'environment') continue;
    const name = (prefix ? prefix + ' / ' : '') + key.replaceAll('_', ' ');
    if (Array.isArray(value)) {
      if (value.every(item => item == null || typeof item !== 'object') && value.length <= 8) pairs.push([name, value.join(' · ')]);
    } else if (value && typeof value === 'object') pairs.push(...flattenSummary(value, name, level + 1));
    else if (value !== null) pairs.push([name, typeof value === 'number' ? number(value, 4) : String(value)]);
  }
  return pairs;
}
function showExperiment() {
  const record = experiments.find(row => row[0] === $('experiment-select').value);
  if (!record) return;
  const [id, category, title, question, method, dataset, reading, limitations, script, plots] = record;
  const output = $('experiment-detail');
  const result = reportData.data?.[id];
  output.replaceChildren(node('h3', id + ' · ' + title), facts([
    ['Research question', question], ['Method', method], ['Dataset', dataset], ['Interpretation', reading],
    ['Limitations', limitations], ['Reproduce', script ? 'python -m scripts.' + script : 'Pending approved measurement and publication'],
  ]));
  if (!result) {
    output.append(node('p', id === 'E11' ? 'Pending. No E11 measurements are published.' : 'Measurements unavailable for this experiment.', 'notice'));
    return;
  }
  if (id === 'E15') renderEvidenceRows(output, result.rows, ['codec', 'archive_bytes', 'original_bytes', 'encode_ms', 'byte_exact']);
  if (id === 'E16') {
    renderEvidenceRows(output, result.sources?.map(row => ({
      source: row.source_id ?? row.label ?? row.filename ?? row.source, original_bytes: row.original_bytes,
      maximum_bytes: row.maximum?.archive_bytes ?? row.maximum_archive_bytes,
      zip_bytes: row.zip?.archive_bytes ?? row.zip_archive_bytes,
    })), ['source', 'original_bytes', 'maximum_bytes', 'zip_bytes']);
    renderEvidenceRows(output, result.scalability, ['size_mib', 'codec', 'archive_bytes', 'byte_exact']);
  }
  const summary = flattenSummary(result);
  if (summary.length) {
    const detail = node('details');
    detail.open = plots.length === 0;
    detail.append(node('summary', 'Measured values'), table(['Metric', 'Measured value'], summary));
    output.append(detail);
  }
  for (const name of plots) {
    const figure = node('figure');
    const image = node('img');
    const label = name.replace(/^[^-]+-/, '').replace('.svg', '').replaceAll('-', ' ');
    image.alt = title + ' · ' + label;
    image.loading = 'lazy';
    image.addEventListener('error', () => image.replaceWith(node('p', 'This chart is unavailable.', 'fine')), {once: true});
    image.src = reportData.plotPrefix + name;
    figure.append(image, node('figcaption', label[0].toUpperCase() + label.slice(1), 'fine'));
    output.append(figure);
  }
  const downloadButton = node('button', 'Download raw JSON', 'secondary');
  downloadButton.type = 'button';
  downloadButton.addEventListener('click', () =>
    download(new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'}), id + '-measurements.json'));
  output.append(downloadButton);
}
function renderEvidenceRows(target, rows, fields) {
  if (!rows?.length) return;
  const present = fields.filter(key => rows.some(row => row[key] !== undefined));
  if (present.length) target.append(table(present.map(key => key.replaceAll('_', ' ')), rows.map(row => present.map(key =>
    typeof row[key] === 'number' ? number(row[key], 4) : row[key]))));
}
async function loadModels() {
  try {
    ui.models = await getJson('/api/v1/models');
    status('service', ui.models.tabular_model_ready ? 'AI model ready' : 'Service ready · AI model unavailable');
    if (ui.models.max_upload_bytes) $('upload-limit').textContent = 'Server upload limit: ' + size(ui.models.max_upload_bytes) + '.';
    if (ui.archiveInfo) showArchiveInfo();
  } catch { status('service', 'Service connection unavailable', 'error'); }
  updateControls();
}
async function loadWorkflows() {
  ui.loadedWorkflows = true;
  $('load-workflows').disabled = true;
  status('workflow-result', 'Reading workflow state…');
  try {
    const [workflows, live, committed] = await Promise.allSettled([
      getJson('/api/v1/workflows'), getJson('/api/v1/experiments'), getJson('/api/v1/evidence'), loadModels(),
    ]);
    const model = ui.models;
    $('model-status').replaceChildren(facts([
      ['Approved optimizer', model?.approved_model_sha256 || 'Unavailable'],
      ['Approved encoders', model?.approved_encoders?.length ? model.approved_encoders.map(codecName).join(', ') : 'None reported'],
      ['Retained learned decoders', model?.retained_decoders?.length ?? 'Unavailable'],
      ['Candidate quality gate', live.status === 'fulfilled' ? live.value.quality_gate?.status : 'Unavailable from live model'],
    ]));
    const state = workflows.status === 'fulfilled' ? workflows.value : null;
    status('workflow-result', state?.status === 'available' ? state.runs.length + ' recent Prefect runs.' :
      state?.reason || 'Prefect status could not be read.');
    const runs = $('workflow-runs');
    runs.replaceChildren();
    for (const run of state?.runs || []) {
      const item = node('details');
      item.append(node('summary', run.name + ' · ' + run.state), facts([
        ['Run identifier', run.run_id], ['Start', run.started], ['End', run.ended],
        ['Run quality gate', run.quality_gate === 'not_reported_by_prefect_state' ? 'Unavailable from Prefect' : run.quality_gate],
        ['Run notification delivery', run.notification_delivery === 'not_reported_by_prefect_state' ? 'Unavailable from Prefect' : run.notification_delivery],
      ]));
      item.append(table(['Task', 'State', 'Attempts', 'Configured retries'], run.tasks.map(task =>
        [task.name, task.state, task.run_count, task.configured_retries])));
      runs.append(item);
    }
    const prior = committed.status === 'fulfilled' ? committed.value.published_experiments?.E12 : null;
    $('delivery-evidence').replaceChildren(facts([
      ['Live publication result', 'Unavailable from Prefect flow state'],
      ['Recorded gate-failure smoke', prior?.validation_failure ?
        (prior.validation_failure.publication_marker_written ? 'Publication marker written' : 'Blocked publication') : 'Unavailable'],
      ['External notification evidence', prior?.external_notification_delivery || 'Unavailable'],
    ]));
  } finally { $('load-workflows').disabled = false; }
}
$('load-workflows').addEventListener('click', loadWorkflows);

experimentChoices();
updateControls();
renderView();
loadModels();
