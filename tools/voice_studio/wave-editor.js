/* Shared visual selection for references and dialogue cuts. No external assets. */
class WaveEditor {
  constructor(host, {label, maxLength=Infinity, minLength=.02, onChange=()=>{}}={}) {
    this.host=host; this.maxLength=maxLength; this.minLength=minLength; this.onChange=onChange;
    this.request=0; this.ready=false; this.duration=0; this.a=0; this.b=0; this.viewA=0; this.viewB=0;
    host.innerHTML=`<p class="wave-status" role="status">Choose audio to see its waveform.</p>
      <div class="wave-canvas-wrap"><canvas height="150" aria-label="${label}. Drag to select audio; use the selection sliders below for keyboard editing."></canvas></div>
      <div class="wave-tools"><button type="button" class="secondary" data-action="play">▶ Play selection</button><button type="button" class="quiet" data-action="stop">Stop</button><button type="button" class="quiet" data-action="zoom">Zoom to selection</button><button type="button" class="quiet" data-action="out">Zoom out</button><button type="button" class="quiet" data-action="fit">Fit all</button></div>
      <label class="wave-pan-label">Scroll waveform<input class="wave-pan" aria-label="Scroll ${label}" type="range" min="0" max="1" step="0.001" value="0"></label>
      <div class="wave-ranges"><label>Selection start<input class="wave-start" aria-label="${label} selection start" type="range" min="0" max="1" step="0.01" value="0"></label><label>Selection end<input class="wave-end" aria-label="${label} selection end" type="range" min="0" max="1" step="0.01" value="1"></label></div><p class="wave-readout hint">Drag across the waveform to keep a phrase. Drag either edge to fine-tune.</p>`;
    this.canvas=host.querySelector('canvas');this.status=host.querySelector('.wave-status');
    this.startSlider=host.querySelector('.wave-start');this.endSlider=host.querySelector('.wave-end');
    this.pan=host.querySelector('.wave-pan');this.readout=host.querySelector('.wave-readout');
    this.audio=new Audio();this.audio.preload='metadata';this.disable(true);
    for(const button of host.querySelectorAll('button'))button.onclick=()=>this.action(button.dataset.action);
    this.startSlider.oninput=()=>this.setSelection(Number(this.startSlider.value),this.b,'start');
    this.endSlider.oninput=()=>this.setSelection(this.a,Number(this.endSlider.value),'end');
    this.pan.onchange=()=>{const width=this.viewB-this.viewA;this.loadView(Number(this.pan.value)*(this.duration-width),width)};
    this.canvas.onpointerdown=e=>this.beginDrag(e);
    this.canvas.onpointermove=e=>this.drag(e);
    this.canvas.onpointerup=e=>{this.drag(e);this.dragMode=null;};
    this.canvas.onpointercancel=()=>{this.dragMode=null;};
    this.audio.onended=()=>this.stop();
    this.resize=new ResizeObserver(()=>this.draw());this.resize.observe(this.canvas);
  }
  disable(disabled){for(const control of this.host.querySelectorAll('button,input'))control.disabled=disabled;}
  reset(){++this.request;this.stop();this.ready=false;this.source=null;this.peaks=[];this.duration=0;this.disable(true);this.status.textContent='Choose audio to see its waveform.';this.readout.textContent='Drag across the waveform to keep a phrase.';this.draw();}
  async load(source, a=0, b=null){
    this.reset();this.source=source;const request=this.request;this.status.textContent='Loading waveform…';
    try{
      const data=await post('waveform',{audio:source});if(request!==this.request)return;
      this.duration=data.duration;this.viewA=data.start;this.viewB=data.end;this.peaks=data.peaks;
      this.audio.src='/media/'+source;this.ready=true;this.disable(false);
      this.startSlider.max=this.duration;this.endSlider.max=this.duration;
      this.setSelection(a,b??Math.min(this.duration,this.maxLength));this.status.textContent='Drag to select. Drag the edges to adjust; zoom for word-level cuts.';
    }catch(e){if(request===this.request){this.status.textContent=e.message;this.ready=false;this.disable(true)}}
  }
  async loadView(start,width){
    if(!this.ready)return;this.stop();const request=++this.request;
    width=Math.max(.1,Math.min(this.duration,width));start=Math.max(0,Math.min(this.duration-width,start));
    this.status.textContent='Loading detail…';
    try{const data=await post('waveform',{audio:this.source,start,end:start+width});if(request!==this.request)return;
      this.viewA=data.start;this.viewB=data.end;this.peaks=data.peaks;this.status.textContent='Drag the selection edges to fine-tune.';this.draw();
    }catch(e){if(request===this.request)this.status.textContent=e.message}
  }
  setSelection(a,b,edge){
    if(!this.ready)return;this.stop();const min=Math.min(this.minLength,this.duration),max=Math.min(this.maxLength,this.duration);
    a=Math.max(0,Math.min(this.duration-min,a));b=Math.max(min,Math.min(this.duration,b));
    if(edge==='start')a=Math.max(0,Math.min(b-min,Math.max(b-max,a)));
    else b=Math.min(this.duration,Math.max(a+min,Math.min(a+max,b)));
    this.a=a;this.b=b;this.startSlider.value=a;this.endSlider.value=b;
    this.readout.textContent=`Selected ${a.toFixed(2)} – ${b.toFixed(2)} s · ${(b-a).toFixed(2)} seconds`;
    this.onChange(a,b);this.draw();
  }
  timeAt(e){const r=this.canvas.getBoundingClientRect();return this.viewA+Math.max(0,Math.min(1,(e.clientX-r.left)/r.width))*(this.viewB-this.viewA)}
  beginDrag(e){if(!this.ready)return;e.preventDefault();this.canvas.setPointerCapture(e.pointerId);this.stop();
    const t=this.timeAt(e), tolerance=(this.viewB-this.viewA)*12/this.canvas.getBoundingClientRect().width;
    this.dragMode=Math.abs(t-this.a)<tolerance?'start':Math.abs(t-this.b)<tolerance?'end':'new';this.anchor=t;
    if(this.dragMode==='new')this.setSelection(t,Math.min(this.duration,t+this.minLength));
  }
  drag(e){if(!this.dragMode)return;const t=this.timeAt(e);
    if(this.dragMode==='new')this.setSelection(Math.min(t,this.anchor),Math.max(t,this.anchor));
    else this.setSelection(this.dragMode==='start'?t:this.a,this.dragMode==='end'?t:this.b,this.dragMode);
  }
  async action(action){
    if(!this.ready)return;
    if(action==='stop')return this.stop();
    if(action==='zoom')return this.loadView(this.a-(this.b-this.a)*.1,(this.b-this.a)*1.2);
    if(action==='out')return this.loadView(this.viewA-(this.viewB-this.viewA)/2,(this.viewB-this.viewA)*2);
    if(action==='fit')return this.loadView(0,this.duration);
    if(action==='play'){
      if(WaveEditor.active&&WaveEditor.active!==this)WaveEditor.active.stop();
      for(const player of document.querySelectorAll('audio'))player.pause();
      WaveEditor.active=this;
      this.stop();this.audio.currentTime=this.a;this.playing=true;
      try{await this.audio.play();this.tick()}catch(e){this.playing=false;this.status.textContent='Playback failed: '+e.message}
    }
  }
  tick(){if(!this.playing)return;if(this.audio.currentTime>=this.b){this.stop();return}this.draw();this.frame=requestAnimationFrame(()=>this.tick());}
  stop(){this.playing=false;this.audio.pause();if(this.frame)cancelAnimationFrame(this.frame);this.draw();}
  draw(){
    const canvas=this.canvas,w=canvas.clientWidth||700,h=150,dpr=window.devicePixelRatio||1;
    canvas.width=w*dpr;canvas.height=h*dpr;const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);
    ctx.fillStyle='#101722';ctx.fillRect(0,0,w,h);if(!this.ready||!this.peaks?.length)return;
    const span=this.viewB-this.viewA,x=t=>(t-this.viewA)/span*w;
    ctx.fillStyle='#345785';ctx.fillRect(Math.max(0,x(this.a)),0,Math.min(w,x(this.b))-Math.max(0,x(this.a)),125);
    ctx.strokeStyle='#a8c5ef';ctx.lineWidth=1;ctx.beginPath();const mid=62;
    this.peaks.forEach((p,i)=>{const px=(i+.5)*w/this.peaks.length;ctx.moveTo(px,mid-p[0]*54);ctx.lineTo(px,mid-p[1]*54)});ctx.stroke();
    for(const t of [this.a,this.b])if(t>=this.viewA&&t<=this.viewB){ctx.fillStyle='#e5edff';ctx.fillRect(x(t)-2,0,4,125);ctx.fillRect(x(t)-6,44,12,28)}
    ctx.fillStyle='#acb9ce';ctx.font='11px system-ui';for(let i=0;i<=5;i++){ctx.textAlign=i===0?'left':i===5?'right':'center';ctx.fillText((this.viewA+span*i/5).toFixed(2)+'s',w*i/5,144)}
    if(this.playing){ctx.fillStyle='#9ef0ba';ctx.fillRect(x(this.audio.currentTime),0,2,125)}
    this.pan.value=this.duration>span?this.viewA/(this.duration-span):0;this.host.querySelector('.wave-pan-label').hidden=span>=this.duration-.001;
  }
}
