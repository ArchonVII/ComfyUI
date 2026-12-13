let sceneRecords = [], sceneDraft = null, sceneDirty = false, sceneWriting = false, sceneLoaded = false;
let scenePickerSignature = '';
const sceneViews = new Map();

function rememberScene() {
  try { localStorage.setItem('voiceStudioScene', sceneDraft?.id || ''); } catch (e) {}
}

function loadSceneDraft(scene) {
  sceneDraft = scene ? structuredClone(scene) : null;
  sceneDirty = false;
  rememberScene();
  renderSceneEditor();
}

function updateScenePanel(state) {
  sceneRecords = state.scenes || [];
  if (!sceneLoaded) {
    sceneLoaded = true;
    let previous;
    try { previous = localStorage.getItem('voiceStudioScene'); } catch (e) {}
    if (!sceneDraft && previous) loadSceneDraft(sceneRecords.find(scene => scene.id === previous));
  }
  const saved = sceneRecords.find(scene => scene.id === sceneDraft?.id);
  if (saved && !sceneDirty && !sceneWriting && saved.version > sceneDraft.version) loadSceneDraft(saved);
  const choices = sceneRecords.map(scene => [scene.id, scene.name]);
  const signature = JSON.stringify(choices);
  if (scenePickerSignature !== signature) {
    scenePickerSignature = signature;
    fillSceneSelect(el('savedScene'), [['', 'Choose a scene…'], ...choices], sceneDraft?.id || '');
  }
  updateSceneActions();
}

function openSavedScene(id) {
  if (sceneDirty || sceneWriting) {
    el('savedScene').value = sceneDraft?.id || '';
    el('sceneStatus').textContent = 'Save or discard your edits before switching scenes.';
    return false;
  }
  loadSceneDraft(sceneRecords.find(scene => scene.id === id));
  return true;
}

function newDialogueScene() {
  if (!openSavedScene('')) return;
  sceneDraft = {id: crypto.randomUUID().replaceAll('-', ''), version: 0, name: '', lines: []};
  addSceneLine();
  el('sceneName').focus();
}

function changeSceneName(name) {
  sceneDraft.name = name;
  markSceneDirty();
}

function markSceneDirty() {
  sceneDirty = true;
  el('sceneStatus').textContent = 'Unsaved edits.';
  updateSceneActions();
}

function discardSceneEdits() {
  loadSceneDraft(sceneRecords.find(scene => scene.id === sceneDraft?.id));
}

function addSceneLine() {
  sceneDraft.lines.push({
    id: crypto.randomUUID().replaceAll('-', ''),
    text: '', preset: el('preset').value || presets[0]?.id || '',
    engine: 'chatterbox-turbo', language: 'English',
  });
  renderSceneEditor();
  markSceneDirty();
}

function changeSceneOrder(index, offset) {
  const lines = sceneDraft.lines;
  const [line] = lines.splice(index, 1);
  lines.splice(index + offset, 0, line);
  renderSceneEditor();
  markSceneDirty();
}

function removeSceneLine(index) {
  sceneDraft.lines.splice(index, 1);
  renderSceneEditor();
  markSceneDirty();
}

function fillSceneSelect(select, entries, value) {
  select.replaceChildren(...entries.map(([key, label]) => new Option(label, key)));
  if (value && !entries.some(([key]) => key === value)) select.add(new Option('Unavailable', value));
  select.value = value;
}

function labeledSceneField(tag, field, label, line, index) {
  const input = makeElement(tag);
  input.id = field + '-' + line.id;
  const title = makeElement('label', label);
  title.htmlFor = input.id;
  input.setAttribute('aria-label', 'Line ' + (index + 1) + ' ' + label.toLowerCase());
  const group = makeElement('div');
  group.append(title, input);
  return {input, group};
}

function renderSceneEditor() {
  el('sceneEditor').hidden = !sceneDraft;
  el('savedScene').value = sceneDraft?.id || '';
  el('sceneName').value = sceneDraft?.name || '';
  sceneViews.clear();
  el('sceneLines').replaceChildren(...(sceneDraft?.lines || []).map(renderSceneLine));
  if (!sceneDirty) el('sceneStatus').textContent = sceneDraft ? '' : 'Create a scene to save dialogue and keep a take for each line.';
  updateSceneActions();
}

function renderSceneLine(line, index) {
  const card = makeElement('article', '', 'scene-line');
  card.id = 'scene-line-' + line.id;
  const header = makeElement('div', '', 'buttons');
  const up = makeAction('Move up', () => changeSceneOrder(index, -1), 'quiet');
  const down = makeAction('Move down', () => changeSceneOrder(index, 1), 'quiet');
  const remove = makeAction('Remove', () => removeSceneLine(index), 'quiet');
  up.setAttribute('aria-label', 'Move line ' + (index + 1) + ' up');
  down.setAttribute('aria-label', 'Move line ' + (index + 1) + ' down');
  remove.setAttribute('aria-label', 'Remove line ' + (index + 1));
  header.append(makeElement('h3', 'Line ' + (index + 1)), up, down, remove);
  const words = labeledSceneField('textarea', 'words', 'Dialogue', line, index);
  words.input.maxLength = 1000;
  words.input.value = line.text;
  words.input.addEventListener('input', () => { line.text = words.input.value; markSceneDirty(); });
  const voice = labeledSceneField('select', 'voice', 'Voice', line, index);
  const engine = labeledSceneField('select', 'model', 'Engine', line, index);
  const language = labeledSceneField('select', 'spoken-language', 'Language', line, index);
  voice.input.addEventListener('change', () => { line.preset = voice.input.value; markSceneDirty(); });
  engine.input.addEventListener('change', () => {
    line.engine = engine.input.value;
    if (!engineLanguages(line.engine).includes(line.language)) line.language = 'English';
    markSceneDirty();
  });
  language.input.addEventListener('change', () => { line.language = language.input.value; markSceneDirty(); });
  const settings = makeElement('div', '', 'scene-settings');
  settings.append(voice.group, engine.group, language.group);
  const footer = makeElement('div', '', 'actions');
  const status = makeElement('p', '', 'hint');
  const buttons = makeElement('div', '', 'buttons');
  const one = makeAction('Generate', () => generateSceneLine(line.id, 1));
  const three = makeAction('Generate 3', () => generateSceneLine(line.id, 3), '');
  const review = makeAction('Review takes', () => showSceneTakes(line.id), 'quiet');
  const video = makeAction('Use keeper for video', () => {
    const kept = takeForSceneLine(line);
    if (kept) takeForVideo(kept);
  });
  buttons.append(one, three, review, video);
  footer.append(buttons, status);
  card.append(header, words.group, settings, footer);
  sceneViews.set(line.id, {index, words: words.input, voice: voice.input, engine: engine.input, language: language.input,
    up, down, remove, status, one, three, review, video});
  return card;
}

function takeForSceneLine(line) {
  const savedLine = sceneRecords.find(scene => scene.id === sceneDraft.id)?.lines.find(saved => saved.id === line.id);
  if (!savedLine || ['text','preset','engine','language'].some(field => line[field] !== savedLine[field])) return;
  return lastTakeState?.outputs.find(take => take.audio === savedLine.approved);
}

function updateSceneActions() {
  el('savedScene').disabled = sceneWriting;
  el('newScene').disabled = sceneWriting;
  el('sceneName').disabled = sceneWriting;
  el('addSceneLine').disabled = sceneWriting;
  el('saveScene').disabled = sceneWriting || !sceneDirty;
  el('discardScene').disabled = sceneWriting || !sceneDirty;
  if (!sceneDraft) return;
  const voices = [['', 'Choose a voice…'], ...presets.map(preset => [preset.id, preset.person + ' — ' + preset.name])];
  const models = Array.from(el('engine').options).filter(option => option.value !== 'chatterbox-vc')
    .map(option => [option.value, engineLabel(option.value) + (availableEngines[option.value] === false ? ' (setup needed)' : '')]);
  const busy = sceneWriting || submittingGeneration || ['queued', 'generating'].includes(generationJob.state);
  for (const line of sceneDraft.lines) {
    const view = sceneViews.get(line.id);
    const languages = engineLanguages(line.engine).map(name => [name, name]);
    const choices = JSON.stringify([voices, models, languages, line.preset, line.engine, line.language]);
    if (view.choices !== choices) {
      view.choices = choices;
      fillSceneSelect(view.voice, voices, line.preset);
      fillSceneSelect(view.engine, models, line.engine);
      fillSceneSelect(view.language, languages, line.language);
    }
    view.words.disabled = view.voice.disabled = view.engine.disabled = view.remove.disabled = sceneWriting;
    view.language.disabled = sceneWriting || languages.length === 1;
    view.up.disabled = sceneWriting || view.index === 0;
    view.down.disabled = sceneWriting || view.index === sceneDraft.lines.length - 1;
    view.one.disabled = view.three.disabled = busy || !line.text.trim() || !presets.some(preset => preset.id === line.preset)
      || availableEngines[line.engine] === false;
    view.review.hidden = !lastTakeState?.outputs.some(take => take.scene_line?.scene === sceneDraft.id && take.scene_line?.line === line.id);
    const kept = takeForSceneLine(line);
    view.video.hidden = !kept;
    view.video.textContent = kept?.duration > videoLimit ? 'Trim keeper for video' : 'Use keeper for video';
    view.status.textContent = kept ? 'Kept take · ' + kept.duration.toFixed(2) + ' s' : '';
  }
}

async function persistScene() {
  if (!sceneDirty) return sceneDraft;
  sceneWriting = true;
  updateSceneActions();
  try {
    const scene = await post('scene', sceneDraft);
    sceneRecords = [...sceneRecords.filter(saved => saved.id !== scene.id), scene];
    loadSceneDraft(scene);
    el('sceneStatus').textContent = 'Scene saved.';
    return scene;
  } finally {
    sceneWriting = false;
    updateSceneActions();
  }
}

async function saveSceneFromEditor() {
  try { await persistScene(); await refresh(); }
  catch (e) { el('sceneStatus').textContent = e.message; }
}

function ensureSceneSaved(context) {
  if (sceneDraft?.id === context.scene && (sceneDirty || sceneWriting)) {
    throw Error('Save or discard your scene edits before keeping a take.');
  }
}

async function generateSceneLine(id, count) {
  if (submittingGeneration || sceneWriting) return;
  submittingGeneration = true;
  generationControls();
  updateSceneActions();
  try {
    const scene = await persistScene();
    const line = scene.lines.find(line => line.id === id);
    await post('generate', {scene: scene.id, line: id, revision: line.revision, count});
    if (activeStep === 'scenes' && sceneDraft?.id === scene.id) showSceneTakes(id);
    await refresh();
  } catch (e) {
    el('sceneStatus').textContent = e.message;
    showStep('scenes');
  } finally {
    submittingGeneration = false;
    generationControls();
    updateSceneActions();
  }
}

function showSceneTakes(line) {
  setTakeScope({scene: sceneDraft.id, line});
  showStep('results');
}

function openSceneLine(context) {
  if (sceneDraft?.id !== context.scene && !openSavedScene(context.scene)) {
    showStep('scenes');
    return;
  }
  showStep('scenes');
  el('scene-line-' + context.line)?.scrollIntoView({block:'nearest'});
}
