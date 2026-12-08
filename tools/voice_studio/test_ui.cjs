// Run: node tools/voice_studio/test_ui.cjs
// Executes the actual page script against a minimal DOM; no server or GPU needed.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');

const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1]
  .replace('refresh();setInterval(refresh,3000);', '');
const nodes = {};
const storage = {};
function element(id) {
  return nodes[id] ??= {
    value: '', dataset: {}, hidden: false, files: [], textContent: '',
    disabled: false, src: '', pause() {}, focus() {},
    removeAttribute(key) { delete this[key]; },
    setAttribute(key, value) { this[key] = value; },
    addEventListener() {}, replaceChildren() {}, append() {}, add() {},
  };
}
const context = vm.createContext({
  document: {getElementById: element},
  localStorage: {getItem: key => storage[key], setItem: (key, value) => storage[key] = value},
  Option: function () {}, structuredClone, console,
});
vm.runInContext(script, context);
vm.runInContext(fs.readFileSync(path.join(__dirname, 'scenes.js'), 'utf8'), context);
const run = code => vm.runInContext(code, context);
run('const readStudioState=refresh;');

async function main() {
  assert.equal(run('fields().engine'), 'chatterbox-turbo', 'Fresh studio uses Turbo');
  run("updateLibraryEntry([])");
  assert.equal(nodes.addVoicePanel.open, true, 'An empty library opens the recording controls');
  nodes.addVoicePanel.open = false;
  run("updateLibraryEntry([])");
  assert.equal(nodes.addVoicePanel.open, false, 'Polling respects a collapsed import panel');
  run("updateGeneration({state:'generating',message:'Generating speech.'}, {'chatterbox-turbo':true,'qwen':false})");
  assert.equal(nodes.generationStatus.textContent, 'Generating speech.');
  assert.equal(nodes.generateAudio.disabled, true);
  run("updateGeneration({state:'done'}, {'chatterbox-turbo':true,'qwen':false})");
  assert.equal(nodes.generationStatus.hidden, true);
  assert.equal(nodes.generateAudio.disabled, false);
  run("el('engine').value='qwen';changeEngine()");
  assert.equal(nodes.soundTools.hidden, true);
  assert.equal(nodes.language.disabled, false);
  assert.equal(nodes.generateAudio.disabled, true);
  assert.match(nodes.engineStatus.textContent, /setup\.ps1/);
  run("el('engine').value='chatterbox-turbo';changeEngine()");
  assert.equal(nodes.soundTools.hidden, false);
  assert.equal(nodes.language.value, 'English');
  assert.equal(nodes.language.disabled, true);
  assert.equal(JSON.parse(storage.voiceStudioDialogue).engine, 'chatterbox-turbo');
  assert.equal(run('nativeFields().norm_loudness'),true);
  run("el('engine').value='chatterbox';changeEngine();el('exaggeration').value='0';el('cfg_weight').value='0.3'");
  assert.equal(nodes.expressionControls.hidden,false);
  assert.equal(nodes.soundTools.hidden,true);
  assert.equal(run('nativeFields().exaggeration'),0,'Zero must remain a valid native value');
  assert.equal(run('nativeFields().cfg_weight'),0.3);
  assert.equal(run('nativeFields().top_k'),undefined);
  run("el('engine').value='chatterbox-multilingual';changeEngine()");
  assert.equal(run('nativeFields().repetition_penalty'),2);
  assert.equal(nodes.language.disabled,false);
  run("el('engine').value='chatterbox-vc';changeEngine()");
  assert.equal(nodes.textTools.hidden,true);
  assert.equal(nodes.conversionPanel.hidden,false);
  assert.equal(nodes.nativePanel.hidden,true);
  assert.equal(nodes.effectTags.hidden,true);
  assert.equal(run('Object.keys(nativeFields()).length'),0);
  run("el('engine').value='chatterbox-turbo';changeEngine()");
  run("showStep('dialogue')");
  assert.equal(nodes['panel-dialogue'].hidden, false);
  assert.equal(nodes['panel-voice'].hidden, true);
  assert.equal(nodes['panel-video'].hidden, true);
  assert.equal(nodes['panel-results'].hidden, true);
  assert.equal(nodes['tab-dialogue']['aria-selected'], 'true');
  run("el('text').value='Keep this draft';showStep('video');showStep('dialogue')");
  assert.equal(nodes.text.value, 'Keep this draft', 'Navigation must preserve form values');
  run("el('preset').value='';el('sample').value='';continueDialogue()");
  assert.equal(nodes['panel-voice'].hidden, false);
  assert.equal(nodes.notice.hidden, false, 'Missing voice must produce a visible error');
  run(`presets=[{id:'B',person:'B',name:'angry',duration:5,language:'English',audio:'x'}];
       el('preset').value='B';el('sample').value='old';
       reuseTake({text:'old take',language:'Spanish'});`);
  assert.equal(nodes.preset.value, '', 'Legacy take must clear unrelated preset');
  assert.equal(nodes.sample.value, '', 'Legacy take must require explicit sample choice');
  assert.equal(nodes.language.value, 'Spanish', 'Reuse must restore target language');

  run("el('preset').value='B';choosePreset();");
  assert.equal(nodes.language.disabled, false, 'Preset must permit another target language');
  assert.equal(nodes.language.value, 'Spanish', 'Preset must not overwrite target language');
  run("el('engine').value='chatterbox-turbo';changeEngine()");
  assert.match(nodes.referenceHint.textContent,/more than 5/,'Short saved reference warning must appear before generation');
  run("el('engine').value='qwen';changeEngine()");
  run("imageKey='scene-in-progress';el('scenePrompt').value='Keep the camera still';reuseTake({preset:'B',text:'Refined words',engine:'qwen',language:'English'});");
  assert.equal(run('imageKey'),'scene-in-progress','Refining speech must preserve video image');
  assert.equal(nodes.scenePrompt.value,'Keep the camera still','Refining speech must preserve scene direction');
  run("selectedTake=null;selectTake({audio:'output/dialogue-long.wav',speaker:'A',duration:16});");
  assert.equal(run('selectedTake'),null,'Long takes must be trimmed before video selection');
  assert.match(nodes.notice.textContent,/15/);

  run("el('excerpt').hidden=false;el('excerpt').src='old';invalidateExcerpt();");
  assert.equal(nodes.excerpt.hidden, true);
  assert.equal(nodes.excerpt.src, undefined);

  const pending = [];
  context.pending = pending;
  context.FileReader = class {
    readAsDataURL() { this.result = 'data:image/png;base64,YQ=='; this.onload(); }
  };
  run(`post=async()=>new Promise(resolve=>pending.push(resolve));
       refresh=async()=>{};el('sceneFile').files=[{size:1}];`);
  const flush = async () => { await Promise.resolve(); await Promise.resolve(); };

  const first = run('uploadImage()');
  await flush();
  const second = run('uploadImage()');
  await flush();
  assert.equal(pending.length, 2);
  pending[1]({image: 'new'});
  await second;
  pending[0]({image: 'old'});
  await first;
  assert.equal(run('imageKey'), 'new', 'Older upload must not replace latest image');

  const third = run('uploadImage()');
  await flush();
  run('clearImage()');
  pending[2]({image: 'cleared-upload'});
  await third;
  assert.equal(run('imageKey'), '', 'Pending upload must not undo audio-only selection');
  assert.equal(run('uploading'), false);

  const preview = run('preview()');
  await flush();
  run('invalidateExcerpt()');
  pending[3]({audio: 'outdated-reference.wav'});
  await preview;
  assert.equal(nodes.excerpt.hidden, true, 'Pending preview must not revive stale excerpt');
  assert.equal(nodes.excerpt.src, undefined);

  run("post=async()=>({id:'saved'});refresh=async()=>{el('preset').value='saved'};");
  await run('savePreset()');
  assert.equal(JSON.parse(storage.voiceStudioDialogue).preset, 'saved',
    'Saving preset must immediately persist selected preset');
  context.requests = [];
  run("el('preset').value='B';imageKey='previous-image';post=async(path,data)=>{requests.push({path,data});return {ok:true}};");
  await run('generateAudioOnly()');
  assert.equal(context.requests[0].path, 'generate');
  assert.equal(context.requests[0].data.image, undefined, 'Speech request must exclude scene fields');
  assert.equal(run('imageKey'), 'previous-image', 'Speech generation must preserve scene draft');
  assert.equal(nodes['panel-results'].hidden, false, 'Generation must navigate to results');
  context.requests.length = 0;
  await run('generateVideo()');
  assert.equal(context.requests.length, 0, 'Video generation must require an image');
  assert.equal(nodes.notice.hidden, false);
  run("selectTake({audio:'output/dialogue-approved.wav',speaker:'A',duration:3,text:'Saved words'});imageKey='scene-image';el('text').value='Different unsynthesized words';");
  await run('generateVideo()');
  assert.equal(context.requests.length, 1);
  assert.equal(context.requests[0].path, 'export', 'Workflow creation must not synthesize speech');
  assert.equal(context.requests[0].data.take, 'dialogue-approved', 'Export must use selected saved audio');

  run(`renderTakeList=()=>{};
    takeScope={scene:'dock',line:'one'};
    let trimScope='not invoked';
    function trimForVideo(){trimScope=takeScope}
    takeForVideo({duration:16});`);
  assert.equal(run('trimScope'), null, 'Trimming from scene history must reveal the saved standalone cut');

  run(`updateSceneActions=()=>{};renderSceneEditor=()=>{};
    const beforeEdit={id:'dock',version:1,lines:[{id:'one',revision:'r1',text:'Before',approved:'output/dialogue-a.wav'}]};
    sceneDraft=structuredClone(beforeEdit);sceneDraft.lines[0].text='Unsaved words';sceneDirty=true;
    let keeperRequests=0;post=async()=>{keeperRequests++;throw Error('Unexpected request');};`);
  await run("keepTake({scene_line:{scene:'dock',line:'one',revision:'r1'},audio:'output/dialogue-b.wav'},{})");
  assert.equal(run('keeperRequests'), 0, 'Keeping a take must never save pending scene edits');
  assert.equal(run('sceneDraft.lines[0].approved'), 'output/dialogue-a.wav');
  assert.equal(run('sceneDirty'), true);

  run(`sceneDraft=structuredClone(beforeEdit);sceneDirty=false;activeStep='scenes';
    sceneRecords=[beforeEdit,{id:'quay',lines:[]}];
    let finishGeneration;post=async()=>new Promise(resolve=>{finishGeneration=resolve});
    refresh=async()=>{};`);
  const generateLine=run("generateSceneLine('one',1)");
  await flush();
  run("openSavedScene('quay');finishGeneration({ok:true});");
  await generateLine;
  assert.equal(run('sceneDraft.id'), 'quay', 'Finishing submission must leave the user in the scene they switched to');
  assert.equal(run('takeScope'), null, 'A pending request must not open a mismatched scene and line');

  run(`el('preset').value='old';post=async()=>({id:'new'});
    const pendingPolls=[];
    fetch=async()=>new Promise(resolve=>pendingPolls.push(resolve));
    const finishState = index=>pendingPolls[index]({json:async()=>({samples:[],presets:[{id:'old'},{id:'new'}],job:{state:'idle'},outputs:[]})});
    updateScenePanel=()=>{};refresh=readStudioState;`);
  const saveVoice=run('savePreset()');
  await flush();
  const poll=run('refresh()');
  run('finishState(0)');
  await saveVoice;
  assert.equal(JSON.parse(storage.voiceStudioDialogue).preset, 'new', 'A newer poll must not lose the newly saved voice from the draft');
  run('finishState(1)');
  await poll;
  assert.equal(run("el('preset').value"), 'new');
  console.log('PASS: navigation, draft preservation, required voice/image, audio-only generation, results routing, voice reuse, target language, preview invalidation, upload ordering, stale responses and preset persistence.');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
