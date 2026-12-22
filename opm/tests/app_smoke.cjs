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
  addEventListener(type,callback){this.listeners??={};(this.listeners[type]??=[]).push(callback)} setAttribute(name,value){this.attributes??={};this.attributes[name]=value} getBoundingClientRect(){return{width:900,height:650,left:0,top:0}}
  querySelectorAll(){return[]} closest(selector){assert.equal(selector,'label');return this} after(){} remove(){}
}
const html=fs.readFileSync(path.join(root,'dist/index.html'),'utf8');
for(const match of html.matchAll(/id="([^"]+)"/g))new Element(match[1]);
const layers=['pressure','margin','co2','geothermal','containment','depth','thickness','porosity','permeability'].map(layer=>{const e=new Element();e.dataset.layer=layer;return e});
const percentiles=[10,50,90].map(p=>{const e=new Element();e.dataset.p=p;return e});
const document={getElementById:id=>nodes.get(id)??null,createElement:()=>new Element(),
  querySelector:s=>s.startsWith('[data-layer=')?layers.find(e=>s.includes('"'+e.dataset.layer+'"')):new Element(),
  querySelectorAll:s=>s.includes('.percentiles')?percentiles:s.includes('.layer-button')?layers:s.includes('[data-layer=')?layers.filter(e=>s.includes('"'+e.dataset.layer+'"')):[]};
const context={document,window:{addEventListener(){}},devicePixelRatio:1,console,Map,Math,Number,String,Boolean,Array,Option:function(text,value){return{text,value}},setTimeout,clearTimeout,setInterval,clearInterval,
  fetch:async url=>{const filename=path.join(root,'dist',url.split('?')[0]);return{ok:fs.existsSync(filename),json:async()=>JSON.parse(fs.readFileSync(filename,'utf8'))}}};
vm.createContext(context);
for(const script of ['app.js','sensitivity.js','operations.js','economics.js','fixes.js'])vm.runInContext(fs.readFileSync(path.join(root,'dist',script),'utf8'),context,{filename:script});
(async()=>{
  // Fetch chains and async populate wrappers finish in microtasks.
  await new Promise(resolve=>setTimeout(resolve,50));
  const state=vm.runInContext('state',context);
  assert.deepEqual(state.model.reservoirs.map(r=>r.id),['gassum','karlebo']);
  assert.equal(state.reservoir.id,'gassum','Expanded Gassum sensitivity should be the default dataset');
  assert.equal(state.reservoir.is_sensitivity,true);
  assert.equal(vm.runInContext('sensitivityState.data.paired.length',context),33);
  assert(nodes.get('sensitivityControls'));
  const rows=context.surfaceRows(state.reservoir.points);
  assert.equal(rows.length,49);
  assert(rows.some(row=>row.has(45)));
  assert.equal(state.reservoir.points.filter(p=>p.interpolated_thickness).length,13);
  assert.equal(state.reservoir.points.filter(p=>p.hobro_correction).length,8);
  const full=state.reservoir.points;
  assert.equal(full.length,2032);
  assert(!state.reservoir.inactive_columns);
  assert(full.every(p=>p.thickness_m>0&&p.pressure_bar.length===13));
  assert.equal(full.filter(p=>p.original_thickness_weight===1).length,81);
  assert.equal(full.filter(p=>p.original_thickness_weight>0&&p.original_thickness_weight<1).length,104);
  assert.equal(full.filter(p=>p.original_thickness_weight===1&&p.seal_interval_m<20&&!p.co2_eligible).length,16);
  assert(full.every(p=>p.co2_eligible===(p.seal_screen==='mapped'&&p.depth_m>=800&&p.thickness_m>=20)));
  state.layer='containment';
  context.render();
  assert.equal(nodes.get('sealLegend').hidden,false);
  assert.equal(nodes.get('pressureMap').innerHTML.match(/class="model-cell"/g).length,full.length);
  assert(!nodes.get('pressureMap').innerHTML.includes('inactive-cell'));
  state.layer='pressure';
  for(const [name,on,mode] of [['beta',true,'10'],['zeta',true,'11'],['beta',false,'01'],['zeta',false,'00']]){
    await context.switchSites(name,on);
    assert.equal(vm.runInContext('sensitivityState.data.mode',context),mode);
    const data=vm.runInContext('sensitivityState.data',context);
    assert.equal(Object.keys(data.power).length,93);
    for(const run of data.qa){
      assert.equal(run.actual_gas_injection_sm3.THORNING>0,mode[0]==='1');
      assert.equal(run.actual_gas_injection_sm3.VOLDUM>0,mode[1]==='1');
    }
  }
  const hobro=rows[33].get(15).point;
  assert.equal(hobro.depth_m,2344);
  assert.equal(hobro.thickness_m,145);
  // Footprint of the 97-column inactive region northeast of Hobro in v0.16.
  const spans=[[21,26],[20,27],[19,30],[18,30],[18,31],[19,31],[20,32],[21,31],[30,31],[30,31],[30,31]];
  const restored=[rows[41].get(24)];
  spans.forEach(([lo,hi],j)=>{
    for(let i=lo;i<=hi;i++)restored.push(rows[33+j].get(i));
  });
  assert.equal(restored.length,97);
  assert(restored.every(cell=>cell && cell.point.thickness_m>=20 && !cell.point.interpolated_thickness));
  const sparse=context.surfaceRows([{grid_i:2,grid_j:2},{grid_i:0,grid_j:0}]);
  assert.equal(sparse[1].size,0);
  assert.equal(sparse[2].get(2).index,0);
  assert.match(nodes.get('econStored').textContent,/Mt/);
  assert.match(nodes.get('econProfit').textContent,/€/);
  for(const year of [0,1,12,20,45,60])assert(Number.isFinite(context.pressureAt(state.reservoir.points[Math.min(100,state.reservoir.points.length-1)],year)));
  assert.equal(nodes.get('rateInput').disabled,false);
  assert.equal(nodes.get('durationInput').disabled,false);
  assert.equal(nodes.get('alphaRate3').disabled,false);
  const savedPressure=state.reservoir.points[500].pressure_bar;
  nodes.get('alphaRate3').listeners.click[0]();
  assert.equal(nodes.get('alphaRate3').attributes['aria-pressed'],'true');
  context.stageOperation({years:35});
  assert.equal(nodes.get('durationInput').value,5);
  assert.equal(nodes.get('rateInput').value,3);
  assert(nodes.get('durationOutput').textContent.includes('35 yr'));
  assert.equal(state.duration,20,'Unapplied 35-year edits must not relabel old results');
  context.previewAlphaOperation('rate',.5);
  context.stageOperation({years:10,geothermal:false});
  assert.equal(state.rate,1,'Staging must not relabel old pressure as a new rate');
  assert.equal(state.reservoir.points[500].pressure_bar,savedPressure);
  assert.equal(nodes.get('applyOperations').disabled,false);
  assert.equal(await context.setAlphaOperation({}),true);
  assert.equal(state.rate,.5);assert.equal(state.duration,10);
  assert.equal(state.geothermalEnabled,false);assert.equal(context.heatPlants().length,0);
  assert.equal(nodes.get('plantLinks').hidden,true);
  assert.equal(nodes.get('injectionCost').textContent,'OFF');
  const changed=vm.runInContext('sensitivityState.data',context);
  assert.equal(changed.paired.length,29);
  for(const row of changed.qa)for(const plant of Object.values(row.actual_water_volumes)){
    assert.equal(plant.injected_sm3,0);assert.equal(plant.produced_sm3,0);
  }
  for(const row of Object.values(changed.power))for(const plant of ['AAR','RAN','VIB','SIL'])assert.equal(row[plant],0);
  const pairedIndex=state.reservoir.times_years.indexOf(30);
  assert.equal(context.pressureAt(state.reservoir.points[500],30),changed.pressure[500][pairedIndex][1],'Use the simulated post-shut-in result without extra subtraction or scaling');
  assert.equal(await context.setAlphaOperation({alpha:false,rate:1,years:20}),true);
  assert.equal(state.rate,0);assert.equal(nodes.get('alphaStatus').textContent,'OFF');
  const stopped=vm.runInContext('sensitivityState.data',context);
  assert(stopped.qa.every(row=>Object.values(row.actual_gas_injection_sm3).every(v=>v===0)));
  context.selectReservoir('karlebo');assert.equal(state.rate,1,'Restore an active proxy rate on reservoir change');
  context.selectReservoir('gassum');assert.equal(state.rate,0,'Restore the saved Alpha-off configuration');
  assert.equal(await context.setAlphaOperation({alpha:true,rate:1,years:20,geothermal:true}),true);
  assert.equal(context.heatPlants().length,4);
  const previous=state.reservoir.points[500].pressure_bar;
  assert.equal(await context.setAlphaOperation({rate:2.9,years:40,geothermal:false}),false,'An unavailable local configuration must retain successful results');
  assert.equal(state.reservoir.points[500].pressure_bar,previous);
  assert.equal(state.rate,1);assert.equal(state.geothermalEnabled,true);
  assert(nodes.get('siteState').textContent.includes('local OPM server'));
  if(process.argv.includes('--catalog')||process.argv.includes('--catalog-off')||process.argv.includes('--requested')){
    const fullCatalog=process.argv.includes('--catalog');
    const alpha=state.reservoir.reference_injector;
    const probe=state.reservoir.points.reduce((best,p,i)=>((p.lon-alpha.lon)**2+(p.lat-alpha.lat)**2)<((state.reservoir.points[best].lon-alpha.lon)**2+(state.reservoir.points[best].lat-alpha.lat)**2)?i:best,0);
    for(const geothermal of (fullCatalog||process.argv.includes('--requested')?[false,true]:[false]))for(const rate of (fullCatalog?[1,2,3]:[2,3]))for(const years of [20,25,30,35,40]){
      assert.equal(await context.setAlphaOperation({rate,years,alpha:true,geothermal,mode:'00'}),true,`Missing ${rate} Mt/yr, ${years} yr, geothermal ${geothermal}`);
      assert.equal(state.rate,rate);assert.equal(state.duration,years);
      assert.equal(Number(nodes.get('durationInput').value),[5,10,20,25,30,35,40].indexOf(years));
      assert.equal(context.heatPlants().length,geothermal?4:0);
      const current=vm.runInContext('sensitivityState.data',context);
      assert.equal(current.qa.filter(row=>row.run_id.startsWith('LHS_')).length,60);
      const index=state.reservoir.times_years.indexOf(years);
      assert(Math.abs(context.pressureAt(state.reservoir.points[probe],years)-current.pressure[probe][index][1])<1e-10);
      assert(context.pressureAt(state.reservoir.points[probe],years)>0,'Alpha probe must exercise a nonzero simulated response');
      const after=state.reservoir.times_years.indexOf(years+5);
      assert(Math.abs(context.pressureAt(state.reservoir.points[probe],years+5)-current.pressure[probe][after][1])<1e-10);
      assert(vm.runInContext('operationCache.size<=6',context));
      assert(nodes.get('siteState').textContent.includes('Recorded Alpha total'));
    }
    console.log(fullCatalog?'PASS: all 30 requested rate/duration/geothermal combinations load exact LHS quantiles and retain correct controls':process.argv.includes('--requested')?'PASS: all twenty 2/3 Mt/year and 20–40-year combinations load exact LHS quantiles with geothermal on and off':'PASS: all ten 2/3 Mt/year and 20–40-year geothermal-off combinations load exact LHS quantiles');
  }
  context.selectReservoir('karlebo');
  assert.equal(state.reservoir.id,'karlebo');
  assert.match(nodes.get('econCapex').textContent,/€/);
  context.selectReservoir('gassum');
  assert.equal(state.reservoir.id,'gassum');
  console.log('PASS: bootstrap, site switches, staged Alpha edits, exact LHS rate/duration, all geothermal off, Alpha off, post-shut-in values, failure rollback and reservoir transitions');
})().catch(error=>{console.error(error);process.exitCode=1});
