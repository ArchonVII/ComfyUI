// Run: node tools/voice_studio/test_wave_editor.cjs
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const pending=[];
const context=vm.createContext({post:()=>new Promise(resolve=>pending.push(resolve)),console});
vm.runInContext(fs.readFileSync(path.join(__dirname,'wave-editor.js'),'utf8'),context);
const WaveEditor=vm.runInContext('WaveEditor',context);
function editor(maxLength=Infinity,minLength=.02){
  return Object.assign(Object.create(WaveEditor.prototype),{
    request:0,ready:true,duration:60,maxLength,minLength,a:0,b:10,
    startSlider:{},endSlider:{},readout:{},status:{},audio:{},
    stop(){},draw(){},disable(){},onChange(a,b){this.changed=[a,b]},
  });
}
async function main(){
  const reference=editor(30,3);
  reference.setSelection(10,59);
  assert.equal(reference.b-reference.a,30,'Reference selection must cap at 30 seconds');
  reference.setSelection(58,60);
  assert.equal(reference.b-reference.a,3,'Reference selection must stay at least 3 seconds within end');
  reference.setSelection(-5,5);
  assert.equal(reference.a,0,'Selection cannot start before audio');
  reference.setSelection(4.9,5,'start');
  assert.equal(reference.b-reference.a,3,'Dragging start handle must preserve minimum length');
  const cut=editor();
  cut.setSelection(.4,1.234);
  assert.equal(cut.a,.4);assert.equal(cut.b,1.234);
  const first=cut.load('old.wav'),second=cut.load('new.wav');
  pending[1]({duration:4,start:0,end:4,peaks:[[0,1]]});await second;
  pending[0]({duration:80,start:0,end:80,peaks:[[0,1]]});await first;
  assert.equal(cut.source,'new.wav','Stale load must not switch audio');
  assert.equal(cut.duration,4,'Stale waveform must not replace new waveform');
  console.log('PASS: reference selection bounds, subsecond cut accuracy, stale waveform isolation.');
}
main().catch(e=>{console.error(e);process.exitCode=1});
