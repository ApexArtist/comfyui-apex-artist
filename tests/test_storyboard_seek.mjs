import fs from 'node:fs';
import assert from 'node:assert/strict';
const src=fs.readFileSync(new URL('../web/apex_storyboard.js',import.meta.url),'utf8').replaceAll('\r','');
const fn=name=>{const a=src.indexOf('    function '+name+'(');assert(a>=0);return src.slice(a,src.indexOf('\n    }',a)+6)};
const start=src.indexOf('    lanes.addEventListener("pointerdown"');
const lane=src.slice(start,src.indexOf('    lanes.addEventListener("dragover"',start));
const window=new EventTarget(),root={focus(){}};
for (const scale of [.4,1,1.75]){
 let click,at=-1,committed=0;
 const lanes={offsetWidth:800,getBoundingClientRect:()=>({left:120-100*scale,width:800*scale,top:50}),addEventListener:(name,f)=>click=f};
 const clip={id:'a',track:2,start:4,duration:8,selected:true},board={tracks:3,clips:[clip]};
 const api=Function('lanes','window','root','seek','board','commit',`const pps=20,LANE=64;let drag=null;function render(){}function onDrag(){}function markCustom(){}
 ${['localPixels','timeAt','trackAt','scrub','startDrag','endDrag'].map(fn).join('\n')}
 ${lane}
 return {scrub,startDrag,endDrag,trackAt}`)(lanes,window,root,t=>at=t,board,()=>committed++);
 const ev={button:0,clientX:120+80*scale,target:{closest:()=>false},preventDefault(){},stopPropagation(){}};
 click(ev);assert.equal(at,9);assert.equal(clip.selected,false);
 window.dispatchEvent(new Event('pointercancel'));
 assert.equal(api.trackAt(50+80*scale),2);
 at=-1;api.scrub(ev);assert.equal(at,9);window.dispatchEvent(new Event('pointerup'));
 at=-1;api.startDrag(ev,clip);window.dispatchEvent(new Event('pointerup'));assert.equal(at,9);
 at=-1;api.startDrag({...ev,ctrlKey:true},clip);window.dispatchEvent(new Event('pointerup'));assert.equal(at,-1);
 assert.equal(clip.start,4);assert.equal(clip.duration,8);assert.equal(clip.render,undefined);
 console.log('passed',scale);
}
