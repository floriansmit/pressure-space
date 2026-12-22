// Exact operating ensembles: reuse cached outputs or ask the local OPM service.
const operationCache=new Map();
let operationError='';
let operationDraft=null;
function operatingConfiguration(){
  return sensitivityState.data?.configuration??{rate:1,years:20,alpha:true,geothermal:true,mode:(state.betaEnabled?'1':'0')+(state.zetaEnabled?'1':'0')};
}
function operationKey(c){return `a${Number(c.alpha)}-r${Number(c.rate).toFixed(1)}-d${c.years}-b${c.mode}-g${Number(c.geothermal)}`.replace('.','p')}
function cacheOperatingData(k,data){
  operationCache.delete(k);operationCache.set(k,data);
  while(operationCache.size>6)operationCache.delete(operationCache.keys().next().value);
  return data;
}
function alphaDeliveredRange(){
  const rows=sensitivityState.data?.qa?.filter(row=>row.run_id.startsWith('LHS_'))??[];
  const masses=rows.map(row=>{
    const gas=row.actual_gas_injection_sm3,total=Object.values(gas).reduce((a,b)=>a+b,0);
    return total?row.actual_injected_co2_mt*(gas.INJ1??0)/total:0;
  });
  return masses.length?[Math.min(...masses),Math.max(...masses)]:null;
}
siteLabel=function(){const c=operatingConfiguration();return[c.alpha?'Alpha':'',state.betaEnabled?'Beta':'',state.zetaEnabled?'Zeta':''].filter(Boolean).join(' + ')||'All CO₂ wells off'};
siteControls=function(){
  const active=Boolean(state.reservoir?.is_sensitivity),c=operationDraft??operatingConfiguration();
  for(const name of ['beta','zeta']){$(name+'Toggle').checked=active&&state[name+'Enabled'];$(name+'Toggle').disabled=sitePending||!active;$(name+'Rate').disabled=true;}
  for(const id of ['rateInput','durationInput'])$(id).disabled=sitePending;
  $('faultState').disabled=active;
  $('alphaToggle').checked=c.alpha;$('geothermalToggle').checked=c.geothermal;
  $('alphaToggle').disabled=$('geothermalToggle').disabled=sitePending||!active;
  $('applyOperations').disabled=sitePending||!active||!operationDraft;
  for(const rate of [1,2,3]){
    $('alphaRate'+rate).disabled=sitePending||!active;
    $('alphaRate'+rate).setAttribute('aria-pressed',String(c.rate===rate));
  }
  els.reservoir.disabled=sitePending;
  $('siteState').hidden=!active;
};
function validateOperatingData(data,c,r){
  if(data.version!==state.model.model_version||data.mode!==c.mode||data.pressure?.length!==r.points.length||!data.power||!data.paired)throw Error('Mismatched operating results');
  if(data.configuration&&operationKey(data.configuration)!==operationKey(c))throw Error('Operating controls do not match simulation');
  if(data.pressure.some(row=>row.length!==r.times_years.length||row.some(q=>q.length!==3||!q.every(Number.isFinite))))throw Error('Incomplete pressure data');
}
async function loadOperatingData(c,r){
  const k=operationKey(c);
  if(operationCache.has(k))return cacheOperatingData(k,operationCache.get(k));
  let data;
  if(c.alpha&&c.geothermal&&c.rate===1&&c.years===20){
    if(!siteCache.has(c.mode)){
      const response=await fetch('data/sites-'+c.mode+'.json?v=20',{cache:'no-store'});
      if(!response.ok)throw Error('Simulated site configuration unavailable');
      siteCache.set(c.mode,await response.json());
    }
    data={...siteCache.get(c.mode),configuration:{...c}};
  }else{
    let response=await fetch('data/operations/'+k+'.json',{cache:'no-store'});
    if(!response.ok){
      response=await fetch('api/operations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(c)});
      if(!response.ok)throw Error('New settings need the local OPM server: python opm/serve_operating_scenarios.py. '+(response.status===409?'Another configuration is running.':''));
      let job=await response.json();
      while(job.state!=='complete'){
        if(job.state==='failed')throw Error(job.error||'OPM configuration failed');
        $('siteState').textContent=`Running OPM configuration: ${job.completed??0}/${job.total??'?'} cases. Map still shows the previous settings.`;
        await new Promise(resolve=>setTimeout(resolve,1500));
        const status=await fetch('api/operations?key='+encodeURIComponent(k),{cache:'no-store'});
        if(!status.ok)throw Error('OPM status unavailable; previous results retained');
        job=await status.json();
      }
      response=await fetch('data/operations/'+k+'.json',{cache:'no-store'});
    }
    if(!response.ok)throw Error('Completed operating data unavailable');
    data=await response.json();
  }
  validateOperatingData(data,c,r);return cacheOperatingData(k,data);
}
async function setAlphaOperation(changes){
  if(sitePending||!state.reservoir?.is_sensitivity)return false;
  const r=state.reservoir,c={...(operationDraft??operatingConfiguration()),...changes};
  operationDraft=null;
  sitePending=true;operationError='';stopPlayback();siteControls();
  $('siteState').textContent='Loading simulated operating configuration… Map retains previous results.';
  try{
    const data=await loadOperatingData(c,r);
    if(state.reservoir!==r)throw Error('Reservoir changed during loading');
    r.points.forEach((point,i)=>point.pressure_bar=data.pressure[i]);
    sensitivityState.data=data;r.sensitivity=data;
    state.betaEnabled=c.mode[0]==='1';state.zetaEnabled=c.mode[1]==='1';
    state.alphaEnabled=c.alpha;state.geothermalEnabled=c.geothermal;
    if($('plantDialog').open)$('plantDialog').close();
    sitePending=false;render();return true;
  }catch(error){operationError=error.message;sitePending=false;render();return false;}
  finally{siteControls();}
}
switchSites=function(name,checked){
  const c=operatingConfiguration(),bits=c.mode.split('');bits[name==='beta'?0:1]=checked?'1':'0';
  return setAlphaOperation({mode:bits.join('')});
};
// Stage several operating edits, then run one ensemble with Apply.
function stageOperation(changes){
  if(sitePending||!state.reservoir?.is_sensitivity)return;
  operationDraft={...(operationDraft??operatingConfiguration()),...changes};operationError='';render();
}
function previewAlphaOperation(kind,value){
  stopPlayback();
  operationDraft={...(operationDraft??operatingConfiguration()),[kind==='rate'?'rate':'years']:value};
  $(kind==='rate'?'rateOutput':'durationOutput').textContent=kind==='rate'?`${value} Mt/yr`:`${value} yr`;
  $('siteState').textContent='Unapplied operating settings. Click Apply; the map still shows the previous results.';siteControls();
}
els.rate.addEventListener('change',e=>stageOperation({rate:Number(e.target.value)}));
els.duration.addEventListener('change',e=>stageOperation({years:injectionDurations[Number(e.target.value)]}));
$('alphaToggle').addEventListener('change',e=>stageOperation({alpha:e.target.checked}));
$('geothermalToggle').addEventListener('change',e=>stageOperation({geothermal:e.target.checked}));
$('applyOperations').addEventListener('click',()=>setAlphaOperation({}));
for(const rate of [1,2,3])$('alphaRate'+rate).addEventListener('click',()=>stageOperation({rate}));
const heatPlantsBeforeOperations=heatPlants;
heatPlants=function(){return state.reservoir?.is_sensitivity&&!operatingConfiguration().geothermal?[]:heatPlantsBeforeOperations()};
const projectsBeforeOperations=renderProjects;
renderProjects=function(){
  if(!state.reservoir?.is_sensitivity)return projectsBeforeOperations();
  const c=operatingConfiguration();
  return state.reservoir.storage_projects.map(item=>{
    const p=project(item),enabled=item.id==='alpha'?c.alpha:item.id==='beta'?state.betaEnabled:state.zetaEnabled;
    const rate=item.id==='alpha'?c.rate:1,duration=item.id==='alpha'?c.years:20;
    const label=!enabled?'OFF':state.year>duration?'SHUT':`${rate.toFixed(1)} Mt/yr`;
    return`<g class="project-marker storage ${enabled?'':'inactive'}" transform="translate(${p.x} ${p.y})"><circle r="6"/><path d="M0-11V8M-4-5H4"/><text x="10" y="-6">${item.name}</text><text x="10" y="6">${label}</text></g>`;
  }).join('');
};
const renderBeforeOperations=render;
render=function(){
  if(state.reservoir?.is_sensitivity){const c=operatingConfiguration();state.alphaEnabled=c.alpha;state.geothermalEnabled=c.geothermal;}
  renderBeforeOperations();
  siteControls();
  if(!state.reservoir?.is_sensitivity)return;
  const c=operatingConfiguration();
  $('alphaStatus').textContent=!c.alpha?'OFF':state.year>c.years?'SHUT':'ACTIVE';
  if(state.betaEnabled)$('betaStatus').textContent=state.year>20?'SHUT':'ACTIVE · 1 Mt/yr';
  if(state.zetaEnabled)$('zetaStatus').textContent=state.year>20?'SHUT':'ACTIVE · 1 Mt/yr';
  $('rateOutput').textContent=c.alpha?`${c.rate.toFixed(1)} Mt/yr target`:`OFF · configured ${c.rate.toFixed(1)} Mt/yr`;
  $('geothermalState').textContent=c.geothermal?'All four doublets: 100 m³/h production and reinjection for 20 years.':'All four plants OFF: no water production, reinjection or pumping energy. CO₂ pressure can still travel through their locations.';
  if(!sitePending)$('siteState').textContent=operationError||`${siteLabel()} · Alpha ${c.alpha?`${c.rate} Mt/yr for ${c.years} years`:'OFF'} · geothermal ${c.geothermal?'ON':'OFF'}. Beta/Zeta and enabled plants use a 20-year schedule.`;
  if(!sitePending&&!operationError&&!operationDraft&&c.alpha){
    const delivered=alphaDeliveredRange();
    if(delivered)$('siteState').textContent+=` Recorded Alpha total across LHS runs: ${delivered[0].toFixed(2)}–${delivered[1].toFixed(2)} Mt. Injection is limited to 285 bar well pressure.`;
  }
  if(operationDraft){
    els.rate.value=operationDraft.rate;els.duration.value=injectionDurations.indexOf(operationDraft.years);
    $('rateOutput').textContent=`${operationDraft.rate} Mt/yr · pending`;$('durationOutput').textContent=`${operationDraft.years} yr · pending`;
    $('siteState').textContent='Unapplied operating settings. Click Apply; the map still shows the previous results.';
  }
};
const selectBeforeOperations=selectReservoir;
selectReservoir=function(id){
  if(state.reservoir?.is_sensitivity&&state.model.reservoirs.find(r=>r.id===id)?.is_sensitivity!==true){
    operationDraft=null;
    state.rate=operatingConfiguration().rate;els.rate.value=state.rate;
    state.alphaEnabled=true;state.geothermalEnabled=true;
  }
  selectBeforeOperations(id);
};
