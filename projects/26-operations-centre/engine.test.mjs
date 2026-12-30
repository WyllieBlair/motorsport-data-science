import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {FEATURES,RULES,SHIFT,accessLeft,answer,debrief,describe,lostWork,queue,runShift,search,standIn,storyFor} from '../../docs/operations-centre/engine.js';
import {STORIES} from '../../docs/operations-centre/attacks.js';
import {machine,machines,people,person} from '../../docs/operations-centre/company.js';

const model=JSON.parse(readFileSync(new URL('../../docs/operations-centre/model.json',import.meta.url)));
const stories=Object.keys(STORIES);
const lines=(w,t)=>w.events.filter(e=>e.t<t).map(e=>`${e.t} ${describe(e)}`);

test('the company is the size the page says',()=>{
  assert.equal(people.length,90);assert.equal(machines.length,98);
  assert.equal(new Set(people.map(p=>p.id)).size,90);assert.equal(Object.keys(RULES).length,21);
});
test('an action never changes anything before it',()=>{
  for(const story of [...stories,null])for(let i=0;i<4;i++){
    const before=runShift(`cause-${i}`,[],{story}),t=150+i*50;
    const targets=[...before.touched].slice(0,6).map(id=>({t,kind:machine[id]?'machine':person[id]?'person':'address',id}));
    const after=runShift(`cause-${i}`,[...targets,{t,kind:'machine',id:'FILES-1'},{t,kind:'person',id:people[3].id}],{story});
    assert.deepEqual(lines(after,t),lines(before,t));
    assert.deepEqual(after.alerts.filter(a=>a.t<t).map(a=>a.id),before.alerts.filter(a=>a.t<t).map(a=>a.id));
  }
});
test('left alone, every attacker does all the damage they came for',()=>{
  for(const story of stories)for(let i=0;i<20;i++)assert.equal(Math.max(...runShift(`alone-${i}`,[],{story}).stages.map(s=>s.level)),5,`${story} ${i}`);
});
test('switching off everything the attacker has used stops them',()=>{
  for(const story of stories)for(let i=0;i<10;i++){
    const alone=runShift(`stop-${i}`,[],{story}),t=alone.stages[1].t+1;
    const actions=[...alone.touched].map(id=>({t,kind:machine[id]?'machine':person[id]?'person':'address',id}));
    const d=debrief(`stop-${i}`,actions,{story});
    assert.equal(d.w.stages.filter(s=>s.t>t).length,0);assert.deepEqual(d.left,[]);assert.equal(d.shutOut,t);
  }
});
test('blocking one address is not enough, because malware has a second',()=>{
  const alone=runShift('second',[],{story:'invoice'}),it=alone.implants[0],t=it.since+5;
  const one=runShift('second',[{t,kind:'address',id:it.homes[0]}],{story:'invoice'});
  assert(one.events.some(e=>e.address===it.homes[1]&&!e.blocked&&e.t>=t+25));
  assert(accessLeft(one,SHIFT-1).includes(it.host));
});
test('putting an infected machine back online lets the attacker return',()=>{
  const it=runShift('back',[],{story:'invoice'}).implants[0],t=it.since+5;
  const off=[{t,kind:'machine',id:it.host}];
  assert(!accessLeft(runShift('back',off,{story:'invoice'}),t+40).includes(it.host));
  assert(accessLeft(runShift('back',[...off,{t:t+30,kind:'machine',id:it.host,undo:true}],{story:'invoice'}),t+40).includes(it.host));
});
test('the ranking and the rules never see which logs belong to the attacker',()=>{
  assert.deepEqual(model.features,FEATURES);
  const w=runShift('blind',[],{story:'shop'}),now=300,before=queue(w,now,model).map(a=>[a.id,a.score]);
  for(const e of w.events)delete e.bad;
  for(const a of w.alerts)delete a.bad;
  w.stages=[];w.touched=new Set;w.implants=[];w.stolen=[];w.story=null;
  assert.deepEqual(queue(w,now,model).map(a=>[a.id,a.score]),before);
});
test('the ranking uses only alerts that have already arrived',()=>{
  const w=runShift('now',[],{story:'invoice'}),now=200,all=queue(w,now,model).map(a=>[a.id,a.score]);
  w.alerts=w.alerts.filter(a=>a.t<=now);w.events=w.events.filter(e=>e.t<=now);
  assert.deepEqual(queue(w,now,model).map(a=>[a.id,a.score]),all);
});
test('every address is one that cannot exist',()=>{
  for(const story of stories)for(const e of runShift('names',[],{story}).events)if(e.address)assert.match(e.address,/\.example$|^10\.|^192\.0\.2\.|^198\.51\.100\.|^203\.0\.113\./);
});
test('every alert can be explained and every log line reads properly',()=>{
  for(const story of [...stories,null])for(let i=0;i<5;i++){
    const w=runShift(`text-${i}`,[],{story});
    for(const a of w.alerts){assert(answer(a,w).text);assert.doesNotMatch(RULES[a.rule].says(a),/undefined|null|NaN/)}
    for(const e of w.events)assert.doesNotMatch(describe(e),/undefined|null|NaN/);
  }
});
test('search matches names exactly and never shows the future',()=>{
  const w=runShift('find',[],{story:null}),p=people.find(p=>w.events.some(e=>e.person===p.id));
  const found=search(w,`person:${p.id} type:login`,100);
  assert(found.every(e=>e.person===p.id&&e.type==='login'&&e.t<=100));
  assert.equal(search(w,'type:network',50).length,w.events.filter(e=>e.type==='network'&&e.t<=50).length);
});
test('lost work is counted once for one person, and by who was really involved',()=>{
  const p=people[0],w=runShift('hours',[{t:0,kind:'machine',id:p.machine},{t:0,kind:'person',id:p.id},{t:420,kind:'machine',id:'FILES-1'}],{story:null});
  assert.deepEqual(lostWork(w,SHIFT),{needed:0,needless:8+45});
});
test('about one shift in six is quiet, and the same number gives the same shift',()=>{
  let quiet=0;
  for(let i=0;i<3000;i++)quiet+=storyFor(`q${i}`)===null;
  assert(Math.abs(quiet/3000-1/6)<.025);
  assert.deepEqual(lines(runShift('77'),SHIFT),lines(runShift('77'),SHIFT));
});
test('a careful analyst with the ranking beats an empty chair',()=>{
  for(const story of stories){const d=standIn('desk',{model,options:{story}});assert(d.reached<4,story);assert.equal(d.unwatched,5)}
});
