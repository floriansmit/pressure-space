// Execute the real browser scripts against exported data with a minimal DOM.
// This verifies bootstrap and scenario transitions; it is not a visual browser test.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.resolve(__dirname,'../..'),nodes=new Map();
class Element{
  constructor(id=''){this.id=id;this.style={};this.dataset={};this.options=[];this.hidden=false;this.value='';this.classList={add(){},remove(){},toggle(){}};}
  set id(id){this._id=id;if(id)nodes.set(id,this)} get id(){return this._id}
  set innerHTML(text){this._html=text;for(const match of text.matchAll(/id="([^"]+)"/g))if(!nodes.has(match[1]))new Element(match[1]);if(this.id==='reservoirSelect')this.options=[...text.matchAll(/<option value="([^"]+)">([^<]+)/g)].map(m=>({value:m[1],text:m[2]}));}
  get innerHTML(){return this._html??''}
  add(option){this.options.push(option)}
  addEventListener(){} setAttribute(){} getBoundingClientRect(){return{width:900,height:650,left:0,top:0}}
  querySelectorAll(){return[]} closest(selector){assert.equal(selector,'label');return this} after(){} remove(){}
}
const html=fs.readFileSync(path.join(root,'dist/index.html'),'utf8');
for(const match of html.matchAll(/id="([^"]+)"/g))new Element(match[1]);
const layers=['pressure','margin','co2','geothermal','depth','thickness','porosity','permeability'].map(layer=>{const e=new Element();e.dataset.layer=layer;return e});
const percentiles=[10,50,90].map(p=>{const e=new Element();e.dataset.p=p;return e});
const document={getElementById:id=>nodes.get(id)??null,createElement:()=>new Element(),
  querySelector:s=>s.startsWith('[data-layer=')?layers.find(e=>s.includes('"'+e.dataset.layer+'"')):new Element(),
  querySelectorAll:s=>s.includes('.percentiles')?percentiles:s.includes('.layer-button')?layers:s.includes('[data-layer=')?layers.filter(e=>s.includes('"'+e.dataset.layer+'"')):[]};
const context={document,window:{addEventListener(){}},devicePixelRatio:1,console,Map,Math,Number,String,Boolean,Array,Option:function(text,value){return{text,value}},setTimeout,clearTimeout,setInterval,clearInterval,
  fetch:async url=>{const filename=path.join(root,'dist',url.split('?')[0]);return{ok:fs.existsSync(filename),json:async()=>JSON.parse(fs.readFileSync(filename,'utf8'))}}};
vm.createContext(context);
for(const script of ['app.js','sensitivity.js','economics.js'])vm.runInContext(fs.readFileSync(path.join(root,'dist',script),'utf8'),context,{filename:script});
(async()=>{
  // Fetch chains and async populate wrappers finish in microtasks.
  await new Promise(resolve=>setTimeout(resolve,50));
  const state=vm.runInContext('state',context);
  assert.deepEqual(state.model.reservoirs.map(r=>r.id),['gassum','bunter_sandstone']);
  assert.equal(state.reservoir.id,'gassum','Expanded Gassum sensitivity should be the default dataset');
  assert.equal(state.reservoir.is_sensitivity,true);
  assert.equal(vm.runInContext('sensitivityState.data.paired.length',context),35);
  assert(nodes.get('sensitivityControls'));
  assert.match(nodes.get('econStored').textContent,/Mt/);
  assert.match(nodes.get('econProfit').textContent,/€/);
  for(const year of [0,1,12,20,45,60])assert(Number.isFinite(context.pressureAt(state.reservoir.points[Math.min(100,state.reservoir.points.length-1)],year)));
  context.selectReservoir('bunter_sandstone');
  assert.equal(state.reservoir.id,'bunter_sandstone');
  assert.match(nodes.get('econCapex').textContent,/€/);
  context.selectReservoir('gassum');
  assert.equal(state.reservoir.id,'gassum');
  console.log('PASS: two-reservoir bootstrap, merged Gassum sensitivity, paired cases and Bunter transition');
})().catch(error=>{console.error(error);process.exitCode=1});
