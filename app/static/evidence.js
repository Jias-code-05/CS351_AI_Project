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
  ['E11', 'CI/CD and deployment', 'Local deployment timing', 'How long does local Docker startup and verification take?', 'Compare two warm-image starts with the same release model and six-archive smoke.', 'Four timed runs on one Windows Docker Desktop host.', 'The startup script includes model and Prefect readiness checks.', 'Scripted replay, warm images and persistent Prefect state; human and GitHub runner time were not measured.', 'measure-e11-local.ps1', []],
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
  renderExperimentCards();
}
$('experiment-group').addEventListener('change', listExperiments);
$('experiment-select').addEventListener('change', showExperiment);
$('load-experiments').addEventListener('click', loadExperiments);
$('back-experiments').addEventListener('click', () => {
  $('experiment-detail-view').hidden = true;
  $('experiment-overview').hidden = false;
  $('experiment-categories').querySelector('button')?.focus();
});
function renderExperimentCards() {
  const categories = $('experiment-categories');
  const cards = $('experiment-cards');
  const selected = $('experiment-group').value;
  categories.replaceChildren();
  cards.replaceChildren();
  const all = node('button', 'All topics', 'category-button');
  all.type = 'button';
  all.setAttribute('aria-pressed', String(!selected));
  all.addEventListener('click', () => { $('experiment-group').value = ''; listExperiments(); });
  categories.append(all);
  for (const category of [...new Set(experiments.map(row => row[1]))]) {
    const count = experiments.filter(row => row[1] === category).length;
    const button = node('button', category + ' · ' + count, 'category-button');
    button.type = 'button';
    button.setAttribute('aria-pressed', String(selected === category));
    button.addEventListener('click', () => { $('experiment-group').value = category; listExperiments(); });
    categories.append(button);
  }
  for (const [id, category, title, question] of experiments.filter(row => !selected || row[1] === selected)) {
    const card = node('article', undefined, 'experiment-card');
    const open = node('button', title + ' →', 'experiment-open');
    open.type = 'button';
    open.addEventListener('click', () => { $('experiment-select').value = id; showExperiment(); });
    card.append(node('span', category, 'eyebrow'), node('h3', title), node('p', question), open);
    cards.append(card);
  }
}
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
    status('experiments-result', (useLive ? 'Approved-model measurements' : 'Saved project measurements') +
      ' · ' + Object.keys(reportData.data || {}).length + ' studies with saved results.' +
      (e16 ? ' The practical archive study covers ' + e16.sources.length + ' files.' : '') +
      (reportData.data?.E11 ? ' Local deployment timing is measured; GitHub runner timing is pending.' :
        ' Deployment timing remains pending.'));
    renderExperimentCards();
    if (!$('experiment-detail-view').hidden) showExperiment();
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
function studyInterpretation(id, result, fallback) {
  if (!result) return 'No measured result has been published for this question.';
  const percent = value => number(100 * value, 1) + '%';
  switch (id) {
    case 'E01': {
      const rows = Object.values(result);
      const smaller = rows.filter(row => row?.median_archive_ratio < 1).length;
      return smaller + ' of ' + rows.length + ' measured media/algorithm groups had a median complete archive smaller than the source. Results vary by file type.';
    }
    case 'E02':
      return 'Bzip2 made the smallest complete archive for ' + (result.new_book_smallest_codec_counts?.bzip2 ?? 0) +
        ' of ' + result.new_book_files + ' new books. The trained text codecs did compress, but did not win this comparison.';
    case 'E03':
      return 'The trained audio codec made the smallest archive on ' + result.trained_codec_smallest_on_test_files +
        ' of ' + result.test_audio_files + ' held-out audio files. This covers the supported speech sample, not all audio.';
    case 'E04':
      return 'On ' + result.test.random_forest_champion.sources + ' test files, the classifier chose the measured best codec ' +
        percent(result.test.random_forest_champion.accuracy) + ' of the time, compared with ' +
        percent(result.test.majority.accuracy) + ' for the simple baseline.';
    case 'E05':
      return 'The served size predictor missed the measured archive size by ' +
        size(result.size.test.hybrid_champion.overall.mae) + ' on average across test rows. Predictions are useful estimates, not guarantees.';
    case 'E06':
      return 'Using only reduced features reached ' + percent(result.pca.validation.classification_accuracy) +
        ' validation accuracy, compared with ' + percent(result.original.validation.classification_accuracy) +
        ' for the original features. Reduction did not improve this accuracy check.';
    case 'E07':
      return 'One learned file group contains only ' + Math.min(...Object.values(result.cluster_quality.cluster_counts)) +
        ' training example. The groups are exploratory and do not prove a reliable compression advantage.';
    case 'E08':
      return 'For the size goal, the full ranker’s test choices were ' +
        percent(result.test.size.full_hybrid.size_regret) + ' larger than the measured best on average, compared with ' +
        percent(result.test.size.fixed_zstd.size_regret) + ' for always choosing Zstandard.';
    case 'E09':
      return 'The mined rules matched ' + result.rule_coverage_files + ' files but changed the top recommendation for ' +
        result.full_vs_no_rules_changed_top_choice + '. Their effect on the final choice was not demonstrated here.';
    case 'E10':
      return result.controlled_shift_blocked_publication ?
        'The controlled five-feature shift was detected, and the quality gate blocked publication in this test.' : fallback;
    case 'E11':
      return 'In two warm-image trials each, the scripted manual sequence averaged ' +
        number(result.summary.manual.mean_total_seconds, 2) + ' seconds and the startup script averaged ' +
        number(result.summary.automated.mean_total_seconds, 2) + ' seconds. Both passed the same byte-exact smoke. This does not measure human effort or GitHub Actions.';
    case 'E12':
      return 'A transient failure recovered on attempt ' + result.with_retry.attempts +
        ' with retry enabled. A separate validation failure blocked publication.';
    case 'E13':
      return result.fresh_process_exact ? 'The tested historical archives restored byte for byte after decoder recovery in a fresh process.' : fallback;
    case 'E14':
      return 'The measured model load took ' + milliseconds(result.model_load_ms) +
        ' on the recorded host. This is a local performance sample, not a live-service guarantee.';
    case 'E15':
      return result.rows?.every(row => row.byte_exact) ?
        'All ' + result.rows.length + ' saved archive comparisons restored their excerpt exactly. ' +
        (result.scale?.results?.some(row => row.size_bytes === 1024 * 1024 && row.status === 'timed_out') ?
          'A separate CPU study timed out at 90 seconds on 1 MiB. ' : '') +
        'The shared model cost and CPU time limit practical use.' : fallback;
    case 'E16':
      return 'The smallest measured Omni archive beat ZIP on ' + result.maximum_wins +
        ' of ' + result.sources.length + ' tested files and lost on ' + result.maximum_losses + '. Your own file may differ.';
    default:
      return fallback;
  }
}
function showExperiment() {
  const record = experiments.find(row => row[0] === $('experiment-select').value);
  if (!record) return;
  const [id, category, title, question, method, dataset, reading, limitations, script, plots] = record;
  const output = $('experiment-detail');
  const result = reportData.data?.[id];
  $('experiment-overview').hidden = true;
  $('experiment-detail-view').hidden = false;
  output.replaceChildren(node('span', category, 'eyebrow'), node('h2', title),
    node('h3', 'Research question'), node('p', question),
    node('h3', 'What the result means'), node('p', studyInterpretation(id, result, reading)),
    node('h3', 'Data and limits'), node('p', dataset + ' ' + limitations));
  if (!result) {
    output.append(node('p', id === 'E11' ? 'Pending. No E11 measurements are published.' : 'Measurements unavailable for this experiment.', 'notice'));
    return;
  }
  if (plots.length) addExperimentChart(output, title, plots[0]);
  else if (id === 'E11') addDeploymentChart(output, result);
  else if (id === 'E16') addPracticalChart(output, result);
  else if (id === 'E13') addRecoveryChart(output, result);
  else output.append(node('p', 'This study has saved measurements but no published chart.', 'fine'));
  const detail = node('details', undefined, 'technical-metrics');
  detail.append(node('summary', 'Technical metrics and methods'), node('p', method, 'fine'),
    node('p', 'Reproduce: ' + (id === 'E11' ? 'powershell -File scripts/measure-e11-local.ps1' :
      (script ? 'python -m scripts.' + script : 'Pending approved measurement and publication')), 'fine'));
  if (id === 'E15') {
    renderEvidenceRows(detail, result.rows, ['codec', 'archive_bytes', 'original_bytes', 'encode_ms', 'byte_exact']);
    renderEvidenceRows(detail, result.scale?.results, ['size_bytes', 'variant', 'method', 'status',
      'archive_bytes', 'encode_seconds', 'decode_seconds', 'peak_process_rss_bytes', 'byte_exact']);
  }
  if (id === 'E11') renderEvidenceRows(detail, result.trials, ['method', 'repetition', 'deployment_seconds', 'verification_seconds', 'total_seconds', 'byte_exact']);
  if (id === 'E16') {
    renderEvidenceRows(detail, result.sources?.map(row => ({
      source: row.source_id ?? row.label ?? row.filename ?? row.source, original_bytes: row.original_bytes,
      maximum_bytes: row.maximum?.archive_bytes ?? row.maximum_archive_bytes,
      zip_bytes: row.zip?.archive_bytes ?? row.zip_archive_bytes,
    })), ['source', 'original_bytes', 'maximum_bytes', 'zip_bytes']);
    renderEvidenceRows(detail, result.scalability, ['size_mib', 'codec', 'archive_bytes', 'byte_exact']);
  }
  const summary = flattenSummary(result);
  if (summary.length) detail.append(table(['Metric', 'Measured value'], summary));
  for (const name of plots.slice(1)) addExperimentChart(detail, title, name);
  const downloadButton = node('button', 'Download raw JSON', 'secondary');
  downloadButton.type = 'button';
  downloadButton.addEventListener('click', () =>
    download(new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'}), id + '-measurements.json'));
  detail.append(downloadButton);
  output.append(detail);
}
function addExperimentChart(target, title, name) {
  const figure = node('figure');
  const image = node('img');
  const label = name.replace(/^[^-]+-/, '').replace('.svg', '').replaceAll('-', ' ');
  image.alt = title + ' · ' + label;
  image.loading = 'lazy';
  image.addEventListener('error', () => image.replaceWith(node('p', 'This chart is unavailable.', 'fine')), {once: true});
  image.src = reportData.plotPrefix + name;
  figure.append(image, node('figcaption', label[0].toUpperCase() + label.slice(1), 'fine'));
  target.append(figure);
}
function addDeploymentChart(target, result) {
  const figure = node('figure', undefined, 'measured-chart');
  figure.append(node('h3', 'Startup and verification, warm local images'));
  const manual = result.summary?.manual?.mean_total_seconds;
  const automated = result.summary?.automated?.mean_total_seconds;
  const scale = Math.max(manual || 0, automated || 0, 1);
  bar(figure, 'Manual sequence', manual, scale, number(manual, 2) + ' seconds');
  bar(figure, 'Startup script', automated, scale, number(automated, 2) + ' seconds');
  figure.append(node('figcaption', 'Shorter bars mean less elapsed time in two scripted trials each. Human interaction and cold builds were excluded.', 'fine'));
  target.append(figure);
}
function addPracticalChart(target, result) {
  const figure = node('figure', undefined, 'measured-chart');
  figure.append(node('h3', 'Complete archive size: Omni compared with ZIP'));
  for (const row of result.sources || []) {
    const label = String(row.source_id || 'File').split('/').pop()
      .replace(':derived-docx', ' · Word document').replace(':4KiB', ' · 4 KiB excerpt');
    const group = node('div', undefined, 'chart-group');
    group.append(node('strong', label));
    const omni = row.maximum_archive_bytes;
    const zip = row.zip_archive_bytes;
    const scale = Math.max(omni || 0, zip || 0, 1);
    bar(group, 'Omni', omni, scale, size(omni));
    bar(group, 'ZIP', zip, scale, size(zip));
    figure.append(group);
  }
  figure.append(node('figcaption', 'Shorter bars mean smaller measured complete archives for the same file.', 'fine'));
  target.append(figure);
}
function addRecoveryChart(target, result) {
  const figure = node('figure', undefined, 'measured-chart');
  const total = result.fresh_process_archives?.length || 0;
  figure.append(node('h3', 'Historical archive recovery checks'));
  bar(figure, 'Exact restores', result.fresh_process_exact ? total : 0, Math.max(total, 1),
    (result.fresh_process_exact ? total : 0) + ' of ' + total);
  bar(figure, 'Corrupt input rejected', result.corrupt_archive_rejected ? 1 : 0, 1,
    result.corrupt_archive_rejected ? 'Yes' : 'No');
  figure.append(node('figcaption', 'Counts come from the saved fresh-process recovery test.', 'fine'));
  target.append(figure);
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
    renderNeuralStudio();
    status('service', ui.models.tabular_model_ready ? 'AI model ready' : 'Service ready · AI model unavailable');
    if (ui.models.max_upload_bytes) $('upload-limit').textContent = 'Server upload limit: ' + size(ui.models.max_upload_bytes) + '.';
    if (ui.archiveInfo) showArchiveInfo();
  } catch { status('service', 'Service connection unavailable', 'error'); }
  updateControls();
}
function renderNeuralStudio() {
  const models = ui.models?.neural_models || [];
  const content = $('neural-studio-content');
  content.replaceChildren();
  if (!models.length) {
    $('neural-intro').textContent = 'Neural text is unavailable until its approved model and decoder are installed.';
    content.append(node('p', 'No approved neural decoder is available. Traditional and other approved methods remain usable.'));
    return;
  }
  const model = models[0];
  $('neural-intro').textContent = 'GPU-trained neural text is available in Advanced for eligible UTF-8 files up to ' +
    size(model.max_input_bytes) + '. Fixed and adaptive modes run on this CPU and can take longer.';
  content.append(node('p', 'This model predicts the next byte from earlier bytes. Arithmetic coding stores those predictions losslessly. Both neural modes share frozen weights; adaptive mode also uses temporary context counts from the current file.'));
  const architecture = node('div', undefined, 'neural-architecture');
  for (const label of ['Previous ' + model.context_bytes + ' bytes',
    model.hidden_units + ' hidden units', '256 next-byte scores', 'Lossless arithmetic archive']) {
    architecture.append(node('span', label));
  }
  content.append(architecture, facts([
    ['Verified architecture', model.architecture.toUpperCase() + ', ' + number(model.parameter_count, 0) + ' parameters'],
    ['Decoder version', model.model_version],
    ['Shared model file', size(model.artifact_bytes)],
    ['Current inference', model.inference_device + ', bounded to ' + size(model.max_input_bytes)],
    ['Decoder integrity', 'Approved hash checked (' + model.model_sha256.slice(0, 12) + '…)'],
  ]));
  const training = ui.models.neural_training_report;
  if (training) {
    content.append(node('h3', 'Recorded training history'),
      node('p', 'The teammate handoff reports ' + number(training.steps, 0) + ' GPU training steps on ' +
        training.device + '. The supplied history reports its best validation result at step ' +
        number(training.best_step, 0) + '. These training claims are from the handoff; local archive and model checks are independently verified.', 'fine'));
    const rows = training.history || [];
    if (rows.length > 1) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 480 150');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', 'Teammate-reported validation bits per byte by training step');
      const maxStep = rows[rows.length - 1].step || 1;
      const high = Math.max(...rows.map(row => row.validation_bits_per_byte));
      const low = Math.min(...rows.map(row => row.validation_bits_per_byte));
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
      path.setAttribute('points', rows.map(row =>
        (20 + 440 * row.step / maxStep).toFixed(1) + ',' +
        (130 - 110 * (high - row.validation_bits_per_byte) / Math.max(high - low, .001)).toFixed(1)).join(' '));
      path.setAttribute('fill', 'none');
      path.setAttribute('stroke', '#4658c6');
      path.setAttribute('stroke-width', '3');
      svg.append(path);
      const figure = node('figure', undefined, 'neural-loss-figure');
      figure.append(svg, node('figcaption', 'Reported validation bits per byte: ' +
        number(rows[0].validation_bits_per_byte, 2) + ' at step 0 to ' +
        number(rows[rows.length - 1].validation_bits_per_byte, 2) + ' at the final recorded step.', 'fine'));
      content.append(figure);
    }
  }
  content.append(node('p', 'To see actual next-byte probabilities, compress an eligible text file with a neural method, then open “How the AI decided” above. The independent E15 study compares complete archives and processing costs.', 'fine'));
}
async function loadWorkflows() {
  ui.loadedWorkflows = true;
  $('load-workflows').disabled = true;
  status('workflow-result', 'Reading workflow state…');
  try {
    const [workflows, live, notification] = await Promise.allSettled([
      getJson('/api/v1/workflows'), getJson('/api/v1/experiments'),
      getJson('/api/v1/notification-status'), loadModels(),
    ]);
    const model = ui.models;
    const state = workflows.status === 'fulfilled' ? workflows.value : null;
    const runs = state?.status === 'available' ? state.runs : [];
    const training = runs.filter(run => !run.flow_name?.startsWith('omni-smtp-verification-'));
    const completed = training.filter(run => run.state === 'COMPLETED').length;
    const failed = training.filter(run => run.state === 'FAILED').length;
    const gate = live.status === 'fulfilled' && model?.tabular_model_ready ? live.value.quality_gate?.status : null;
    const delivery = notification.status === 'fulfilled' ? notification.value : null;
    const emailVerified = delivery?.status === 'verified' &&
      delivery.smtp_acceptance === 'both_messages_accepted' &&
      delivery.recipient_receipt === 'both_messages_user_confirmed';
    $('mlops-summary').replaceChildren(
      insightCard('AI model', model?.tabular_model_ready ? 'Ready' : 'Unavailable',
        model?.tabular_model_ready ? 'An approved model is loaded for recommendations.' : 'The service has no approved model loaded.',
        model?.tabular_model_ready ? 'mint' : 'gold'),
      insightCard('Model validation', gate === 'passed' ? 'Passed' : gate === 'failed' ? 'Failed' : 'Unknown',
        gate === 'passed' ? 'The loaded model passed its recorded publication checks.' :
          gate === 'failed' ? 'The recorded checks rejected this model.' : 'No validation result is available for the loaded model.',
        gate === 'passed' ? 'mint' : 'gold', 'Validation is the recorded gate for the currently loaded model, not a past training run.'),
      insightCard('Training history', state?.status === 'available' ?
        completed + ' completed · ' + failed + ' failed' : 'Unavailable',
      state?.status === 'available' ? 'Counts cover ' + training.length + ' training checks among the latest ' +
        runs.length + ' workflows. A past failure does not mean the current app is broken.' :
        'The training service has not returned recent run states.', 'blue'),
      insightCard('Email notifications', emailVerified ? 'Verified' : 'Not verified',
        emailVerified ? 'A completion and a failure email arrived in the ' + delivery.scope +
          ' test on ' + delivery.verified_date + '. This does not verify a different deployment.' :
          'No confirmed email-delivery record is available for this build.', emailVerified ? 'violet' : 'gold'),
    );
    $('model-status').replaceChildren(facts([
      ['Approved optimizer', model?.approved_model_sha256 || 'Unavailable'],
      ['Approved encoders', model?.approved_encoders?.length ? model.approved_encoders.map(codecName).join(', ') : 'None reported'],
      ['Retained learned decoders', model?.retained_decoders?.length ?? 'Unavailable'],
      ['Current model gate', gate || 'Unavailable from live model'],
    ]));
    status('workflow-result', state?.status === 'available' ?
      'Showing the latest ' + runs.length + ' workflows. Earlier failures are historical.' :
      state?.reason || 'Training history could not be read.');
    const trace = $('workflow-runs');
    trace.replaceChildren(node('h2', 'Recent training runs'));
    for (const run of runs) {
      const item = node('details');
      item.append(node('summary', (run.flow_name || run.name) + ' · ' + (run.state === 'COMPLETED' ? 'Completed' : run.state === 'FAILED' ? 'Failed' : run.state)), facts([
        ['Run identifier', run.run_id], ['Start', run.started], ['End', run.ended],
        ['Run quality gate', run.quality_gate === 'not_reported_by_prefect_state' ? 'Unavailable from Prefect' : run.quality_gate],
        ['Run notification delivery', run.notification_delivery === 'not_reported_by_prefect_state' ? 'Unavailable from Prefect' : run.notification_delivery],
      ]));
      item.append(table(['Task', 'State', 'Attempts', 'Configured retries'], run.tasks.map(task =>
        [task.name, task.state, task.run_count, task.configured_retries])));
      trace.append(item);
    }
    $('delivery-evidence').replaceChildren(facts([
      ['Notification method tested', emailVerified ? delivery.provider.toUpperCase() : 'No verified method'],
      ['Verification scope', emailVerified ? delivery.scope : 'Unavailable'],
      ['Completion run', emailVerified ? delivery.completed_run_id : 'Unavailable'],
      ['Failure run', emailVerified ? delivery.failed_run_id : 'Unavailable'],
    ]));
  } finally { $('load-workflows').disabled = false; }
}
$('load-workflows').addEventListener('click', loadWorkflows);

experimentChoices();
updateControls();
renderView();
loadModels();
