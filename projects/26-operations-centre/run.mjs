// Makes the training shifts and runs the tests. See README.md for the order.
//   node run.mjs shifts > ../../data/operations-centre/alerts.csv
//   node run.mjs test   > results/shifts.csv
import {readFileSync} from 'node:fs';
import {Worker,isMainThread,parentPort,workerData} from 'node:worker_threads';
import {availableParallelism} from 'node:os';
import {FEATURES,SHIFT,queue,runShift,standIn} from '../../docs/operations-centre/engine.js';
import {STORIES} from '../../docs/operations-centre/attacks.js';
import {random} from '../../docs/operations-centre/company.js';

const names=Object.keys(STORIES),read=path=>JSON.parse(readFileSync(new URL(path,import.meta.url)));
const TRAIN=1800,CHECK=600,TEST=100; // shifts to learn from, shifts to check on, and test shifts for each break-in

// Alerts as an analyst would have seen them at three moments of each shift.
function shifts(from,to){
  const rows=[];
  for(let i=from;i<to;i++){
    const set=i<TRAIN?'train':'check',seed=`${set}-${i}`,story=[...names,null][i%6],r=random(seed,'moments'),w=runShift(seed,[],{story,noise:[.7,1,1.6][Math.floor(i/6)%3]});
    for(let n=0;n<3;n++){
      const now=r.between(60,SHIFT);
      for(const a of queue(w,now,null,'arrival'))rows.push([set,seed,story??'none',now.toFixed(1),+a.bad,...a.x.map(v=>+v.toFixed(3))].join());
    }
  }
  return rows;
}

// The same stand-in analyst works each new shift with its alerts in a different order.
function test(from,to){
  const model=read('../../docs/operations-centre/model.json'),unseen=read('results/unseen.json'),rows=[];
  for(let i=from;i<to;i++){
    const story=names[i%5],seed=`test-${i}`;
    for(const [load,noise] of [['usual',1],['double',2]])for(const [order,m] of [['arrival',null],['severity',null],['model',model],['unseen',unseen[story]]]){
      const d=standIn(seed,{model:m,order:m?'model':order,options:{story,noise}});
      rows.push([seed,story,load,order,d.firstOpened??'',d.first===null?'':(d.first-d.alone.stages[0].t).toFixed(1),d.reached,d.unwatched,+(d.shutOut!==null||!d.w.stages.length),d.lost.needed.toFixed(2),d.lost.needless.toFixed(2)].join());
    }
  }
  return rows;
}

const jobs={shifts:[shifts,TRAIN+CHECK,['set','shift','story','now','real',...FEATURES.map(f=>`"${f}"`)]],
  test:[test,TEST*5,['shift','story','load','order','opened before the first real one','minutes from entry to finding it','reached','reached if unwatched','shut out','needed hours offline','needless hours offline']]};
if(isMainThread){
  const name=process.argv[2],[,size,header]=jobs[name],parts=availableParallelism();
  const out=await Promise.all(Array.from({length:parts},(_,i)=>new Promise((done,fail)=>new Worker(new URL(import.meta.url),{workerData:[name,Math.floor(size*i/parts),Math.floor(size*(i+1)/parts)]}).on('message',done).on('error',fail))));
  process.stdout.write([header.join(),...out.flat()].join('\n')+'\n');
}else{
  const [name,from,to]=workerData;
  parentPort.postMessage(jobs[name][0](from,to));
}
