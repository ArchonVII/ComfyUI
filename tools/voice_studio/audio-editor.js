/* Visual, non-destructive cut list. Saved sources are never modified. */
let referenceWave=null,cutWave=null,editorTakes=[],pieces=[],editIndex=-1,undoEdits=[],assemblyRevision=0;
let assemblyBusy=false,assemblyPlayRequest=0;
async function saveSelectedClip(){
  if(!cutWave?.ready)return error(Error('Choose a take and select a phrase first.'));
  const button=el('saveClip');if(button.disabled)return;
  const data={audio:cutWave.source,start:cutWave.a,end:cutWave.b,title:el('clipName').value};
  button.disabled=true;el('clipStatus').textContent='Saving clip…';
  try{const clip=await post('clip',data);await refresh();el('clipStatus').textContent='Saved “'+clip.title+'” permanently. Add it from the clip library below.';}
  catch(e){el('clipStatus').textContent=e.message}finally{button.disabled=false}
}
let clipLibrarySignature='';
function renderClipLibrary(clips){
  const signature=JSON.stringify(clips);if(signature===clipLibrarySignature)return;clipLibrarySignature=signature;
  const library=el('clipLibrary');library.replaceChildren();
  if(!clips.length){library.textContent='No saved clips yet. Select a phrase above and save it here.';return;}
  for(const clip of clips){
    const row=document.createElement('div');row.className='piece';
    const name=document.createElement('span');name.textContent=clip.title+' · '+clip.duration.toFixed(2)+'s';
    const player=document.createElement('audio');player.controls=true;player.preload='none';player.src='/media/'+clip.audio;
    const add=document.createElement('button');add.textContent='＋ Add to new file';add.onclick=()=>{
      if(pieces.length>=50)return error(Error('Use at most 50 clips per file.'));
      rememberEdit();pieces.push({audio:clip.audio,start:0,end:clip.duration});editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';assemblyChanged();
    };
    const trim=document.createElement('button');trim.textContent='Select / trim';trim.className='quiet';trim.onclick=()=>openEditor(clip);
    row.append(name,add,trim,player);library.append(row);
  }
}
function loadReferenceWave(sample){
  if(!referenceWave)referenceWave=new WaveEditor(el('referenceWave'),{label:'Reference waveform',minLength:3,maxLength:30,onChange:(a,b)=>{
    el('start').value=a;el('duration').value=b-a;invalidateExcerpt();
  }});
  if(!sample)return referenceWave.reset();
  referenceWave.load(sample.audio,Number(el('start').value),Number(el('start').value)+Number(el('duration').value));
}
function ensureCutWave(){
  if(!cutWave)cutWave=new WaveEditor(el('cutWave'),{label:'Take waveform',onChange:()=>{el('pieceAction').disabled=false;}});
}
function updateEditorTakes(rows){
  editorTakes=rows;const picker=el('editSource'),previous=picker.value;
  const signature=JSON.stringify(rows.map(r=>[r.audio,r.title]));if(picker.dataset.signature===signature)return;
  picker.dataset.signature=signature;picker.replaceChildren(new Option('Choose a take to cut…',''));
  for(const take of rows)picker.add(new Option((take.title||take.speaker)+(take.performance?' / '+take.performance:'')+' · '+take.duration.toFixed(1)+'s · '+take.audio.split('/').pop(),take.audio));
  if(rows.some(t=>t.audio===previous))picker.value=previous;
}
function openEditor(take){
  showStep('results');el('audioEditor').hidden=false;ensureCutWave();
  editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';
  if(take&&!editorTakes.some(t=>t.audio===take.audio))updateEditorTakes([...editorTakes,take]);
  if(take?.edit){
    rememberEdit();pieces=structuredClone(take.edit.parts);el('assemblyFades').checked=take.edit.fades;
    el('assemblyName').value=take.title||'Combined take';assemblyChanged();
    if(pieces.length){el('pieceAction').disabled=true;el('editSource').value=pieces[0].audio;cutWave.load(pieces[0].audio,pieces[0].start,pieces[0].end)}
  }else if(take){el('editSource').value=take.audio;changeCutSource();}
  else if(!cutWave.ready&&pieces.length){cutWave.load(pieces[0].audio,pieces[0].start,pieces[0].end);el('editSource').value=pieces[0].audio}
  renderPieces();el('audioEditor').scrollIntoView({behavior:'smooth',block:'start'});
}
function changeCutSource(){
  ensureCutWave();editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';el('pieceAction').disabled=true;
  const audio=el('editSource').value;if(audio)cutWave.load(audio);else cutWave.reset();
}
function rememberEdit(){undoEdits.push({pieces:structuredClone(pieces),title:el('assemblyName').value,fades:el('assemblyFades').checked});if(undoEdits.length>30)undoEdits.shift();}
function startNewFile(){
  if(assemblyBusy)return;
  rememberEdit();pieces=[];editIndex=-1;el('assemblyName').value='Combined take';el('assemblyFades').checked=true;
  el('pieceAction').textContent='＋ Add selection to new file';assemblyChanged();
  el('assemblyStatus').textContent='New file started. Saved clips and takes are unchanged. Undo restores your previous draft.';
}
function trimForVideo(take){
  if(assemblyBusy)return error(Error('Wait for the current audio save or preview to finish.'));
  openEditor(take);startNewFile();
  el('assemblyStatus').textContent='Select up to 15 seconds, add the selection, then save your new take. Undo restores your previous arrangement.';
}
function assemblyChanged(){
  ++assemblyRevision;++assemblyPlayRequest;const player=el('assemblyPreview');player.pause();player.hidden=true;player.removeAttribute('src');
  el('assemblyStatus').textContent='';renderPieces();
  try{localStorage.setItem('voiceStudioAssembly',JSON.stringify({pieces,title:el('assemblyName').value,fades:el('assemblyFades').checked}))}catch(e){}
}
function addPiece(){
  if(!cutWave?.ready)return error(Error('Choose a take and wait for its waveform.'));
  if(editIndex<0&&pieces.length>=50)return error(Error('Use at most 50 pieces per assembly.'));
  rememberEdit();const piece={audio:cutWave.source,start:cutWave.a,end:cutWave.b};
  if(editIndex<0)pieces.push(piece);else pieces[editIndex]=piece;
  editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';assemblyChanged();
}
function adjustPiece(index){
  editIndex=index;const p=pieces[index];ensureCutWave();el('editSource').value=p.audio;
  el('pieceAction').disabled=true;el('pieceAction').textContent='Apply trim to piece '+(index+1);
  cutWave.load(p.audio,p.start,p.end);el('cutWave').scrollIntoView({behavior:'smooth',block:'center'});
}
function movePiece(index,delta){const target=index+delta;if(target<0||target>=pieces.length)return;rememberEdit();[pieces[index],pieces[target]]=[pieces[target],pieces[index]];editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';assemblyChanged();}
function removePiece(index){rememberEdit();pieces.splice(index,1);editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';assemblyChanged();}
function undoAssembly(){const previous=undoEdits.pop();if(!previous)return;pieces=previous.pieces;el('assemblyName').value=previous.title;el('assemblyFades').checked=previous.fades;editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';assemblyChanged();}
function renderPieces(){
  const list=el('pieceList');list.replaceChildren();let total=0;
  pieces.forEach((p,index)=>{
    const row=document.createElement('div');row.className='piece';row.draggable=true;
    row.ondragstart=e=>{e.dataTransfer.setData('text/plain',String(index));e.dataTransfer.effectAllowed='move'};
    row.ondragover=e=>e.preventDefault();row.ondrop=e=>{e.preventDefault();const raw=e.dataTransfer.getData('text/plain');if(!/^\d+$/.test(raw))return;const from=Number(raw);if(!Number.isInteger(from)||from<0||from>=pieces.length||from===index)return;rememberEdit();const item=pieces.splice(from,1)[0];pieces.splice(index,0,item);editIndex=-1;el('pieceAction').textContent='＋ Add selection to new file';assemblyChanged()};
    const name=document.createElement('span');const source=editorTakes.find(t=>t.audio===p.audio);
    name.textContent=(index+1)+'. '+(source?.title||source?.speaker||'Saved take')+' · '+p.start.toFixed(2)+'–'+p.end.toFixed(2)+'s';
    const length=p.end-p.start;total+=length;row.style.borderLeft='4px solid '+['#91b4ff','#c4a5f5','#8ad0b8','#efbf84'][index%4];row.append(name);
    for(const [label,action] of [['Trim',()=>adjustPiece(index)],['↑',()=>movePiece(index,-1)],['↓',()=>movePiece(index,1)],['Remove',()=>removePiece(index)]]){
      const button=document.createElement('button');button.className='quiet';button.textContent=label;button.setAttribute('aria-label',label==='↑'?'Move piece '+(index+1)+' earlier':label==='↓'?'Move piece '+(index+1)+' later':label+' piece '+(index+1));button.onclick=action;
      if(label==='↑')button.disabled=index===0;if(label==='↓')button.disabled=index===pieces.length-1;row.append(button);
    }list.append(row);
  });
  if(!pieces.length)list.textContent='Add the good phrases from one or more takes. They will play in this order.';
  el('assemblyTotal').textContent=pieces.length+' pieces · '+total.toFixed(2)+' seconds'+(total>15?' · longer than H3’s 15-second limit':'');
  el('previewAssembly').disabled=!pieces.length||assemblyBusy;el('saveAssembly').disabled=!pieces.length||assemblyBusy;el('undoAssembly').disabled=!undoEdits.length;
  el('startNewFile').disabled=assemblyBusy;
}
async function assembleAudio(preview){
  if(!pieces.length||assemblyBusy)return;
  const revision=assemblyRevision,request=++assemblyPlayRequest;
  const data={parts:structuredClone(pieces),fades:el('assemblyFades').checked,title:el('assemblyName').value,preview};
  assemblyBusy=true;renderPieces();el('assemblyStatus').textContent=preview?'Building preview…':'Saving combined take…';
  try{
    const result=await post('assemble',data);
    if(preview){if(request!==assemblyPlayRequest||revision!==assemblyRevision)return;
      const player=el('assemblyPreview');player.src='/media/'+result.audio;player.hidden=false;cutWave?.stop();
      el('assemblyStatus').textContent='Preview ready. Listen here before saving.';
      player.play().catch(()=>{});
    }else{
      await refresh();el('assemblyStatus').textContent='Saved “'+(result.title||'Combined take')+'” in your takes below. No workflow was created.';
      if(revision===assemblyRevision){const player=el('assemblyPreview');player.src='/media/'+result.audio;player.hidden=false;}
    }
  }catch(e){el('assemblyStatus').textContent=e.message}
  finally{assemblyBusy=false;renderPieces()}
}
el('assemblyName').addEventListener('input',assemblyChanged);
el('assemblyFades').addEventListener('change',assemblyChanged);
try{const saved=JSON.parse(localStorage.getItem('voiceStudioAssembly')||'null');if(saved&&Array.isArray(saved.pieces)&&saved.pieces.length<=50){pieces=saved.pieces.filter(p=>typeof p.audio==='string'&&Number.isFinite(p.start)&&Number.isFinite(p.end)&&p.end>p.start);el('assemblyName').value=saved.title||'Combined take';el('assemblyFades').checked=saved.fades!==false}}catch(e){}

// Audition one source at a time, including detached waveform-selection players.
document.addEventListener('play',event=>{if(event.target.tagName!=='AUDIO')return;WaveEditor.active?.stop();for(const player of document.querySelectorAll('audio'))if(player!==event.target)player.pause();},true);
