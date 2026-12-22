// Paired experiments isolate parameter effects; quantiles belong to the joint LHS only.
const sensitivityState = {data:null, parameter:'ensemble', level:'reference'};
const sensitivityLabels = {
  permeability_multiplier:'Permeability multiplier', porosity_multiplier:'Porosity multiplier',
  thickness_sigma:'Thickness offset (SD)', vertical_to_horizontal_perm_ratio:'Kv/Kh',
  rock_compressibility_per_bar:'Rock compressibility (1/bar)', boundary_pore_volume_multiplier:'Edge pore-volume multiplier',
  salinity_mol_kg:'Salinity (mol/kg water)', temperature_c:'Reservoir temperature (°C)',
  irreducible_water:'Irreducible water saturation', gas_endpoint:'Gas relative-permeability endpoint',
  water_exponent:'Water Corey exponent', gas_exponent:'Gas Corey exponent', capillary_pressure_bar:'Capillary pressure scale (bar)',
  fault_state:'Fault state'
};
const siteCache=new Map();
let sitePending=false;
function siteLabel(){
  return ['Alpha',state.betaEnabled?'Beta':'',state.zetaEnabled?'Zeta':''].filter(Boolean).join(' + ');
}
function siteControls(){
  const g=state.reservoir?.is_sensitivity;
  for(const name of ['beta','zeta']){
    $(name+'Toggle').checked=!!g&&state[name+'Enabled'];
    $(name+'Toggle').disabled=sitePending||!g;
    $(name+'Rate').disabled=true;
  }
  for(const id of ['rateInput','durationInput','faultState'])$(id).disabled=!!g;
  $('siteState').hidden=!g;

}
async function switchSites(name,checked){
  if(sitePending||!state.reservoir.is_sensitivity)return;
  const r=state.reservoir;
  const mode=['beta','zeta'].map(k=>Number(k===name?checked:state[k+'Enabled'])).join('');
  sitePending=true;siteControls();
  $('siteState').textContent='Loading simulated configuration…';
  try{
    if(!siteCache.has(mode)){
      const response=await fetch('data/sites-'+mode+'.json?v=20',{cache:'no-store'});
      if(!response.ok)throw Error('Missing scenario');
      const data=await response.json();
      if(data.mode!==mode||data.version!==state.model.model_version||data.pressure.length!==r.points.length||!data.power)throw Error('Mismatched scenario');
      siteCache.set(mode,data);
    }
    const data=siteCache.get(mode);
    r.points.forEach((point,i)=>point.pressure_bar=data.pressure[i]);
    sensitivityState.data=data;
    state.betaEnabled=mode[0]==='1';state.zetaEnabled=mode[1]==='1';
    if($('plantDialog').open)$('plantDialog').close();
    sitePending=false;
    render();
  }catch(error){
    $('siteState').textContent='Configuration unavailable. Still showing '+siteLabel()+'.';
    console.error(error);
  }finally{sitePending=false;siteControls()}
}
let sensitivityReady = null;
const priorPopulateSensitivity = populateReservoirs;
populateReservoirs = async function(){
  try {
    await priorPopulateSensitivity();
    sensitivityReady ??= Promise.resolve().then(()=>{
      const reservoir = state.model?.reservoirs?.find(r=>r.id==='gassum');
      if(!reservoir?.sensitivity) throw Error('Expanded sensitivity results unavailable');
      sensitivityState.data = reservoir.sensitivity;
      siteCache.set('00',{...reservoir.sensitivity,pressure:reservoir.points.map(p=>p.pressure_bar)});
      return sensitivityState.data;
    });
    await sensitivityReady;
    const reservoir = state.model.reservoirs.find(r=>r.id==='gassum');
    if(!$('sensitivityControls')) {
      const panel=document.createElement('section');panel.id='sensitivityControls';panel.hidden=true;
      panel.innerHTML='<label class="field-label">Pressure sensitivity<select class="field-select" id="sensitivityParameter"></select></label><label class="field-label">Setting<select class="field-select" id="sensitivityLevel"></select></label><p id="sensitivityDescription" style="font-size:12px;line-height:1.5"></p>';
      els.reservoir.closest('label').after(panel);
      $('sensitivityParameter').innerHTML='<option value="ensemble">Joint LHS · P10/P50/P90</option>'+Object.entries(sensitivityLabels).map(([key,label])=>`<option value="${key}">${label}</option>`).join('');
      $('sensitivityParameter').onchange=e=>{sensitivityState.parameter=e.target.value;sensitivityState.level='reference';updateSensitivityLevels();render();};
      $('sensitivityLevel').onchange=e=>{sensitivityState.level=e.target.value;render();};
      updateSensitivityLevels();
    }
    els.reservoir.value=reservoir.id;selectReservoir(reservoir.id);
  }catch(error){console.error(error);}
};
function sensitivityCase(){
  const d=sensitivityState.data;
  if(!d||sensitivityState.parameter==='ensemble')return null;
  return d.paired.find(c=>c.parameter===sensitivityState.parameter&&c.level===sensitivityState.level)
    ||d.paired.find(c=>c.parameter==='reference');
}
function updateSensitivityLevels(){
  const key=sensitivityState.parameter;
  const levels=[['reference','Reference'],...sensitivityState.data.paired.filter(c=>c.parameter===key).map(c=>[c.level,`${c.level}: ${Number.isFinite(c.parameters[key])?Number(c.parameters[key]).toPrecision(4):c.parameters[key]}`])];
  $('sensitivityLevel').innerHTML=levels.map(([value,label])=>`<option value="${value}">${label}</option>`).join('');
  $('sensitivityLevel').disabled=key==='ensemble';
}
const priorSensitivityPressure=pressureAt;
pressureAt=function(point,year=state.year){
  if(!state.reservoir?.is_sensitivity)return priorSensitivityPressure(point,year);
  const c=sensitivityCase();
  if(!c)return seriesValue(point.pressure_bar,year,{10:0,50:1,90:2}[state.percentile]);
  const index=point.sensitivity_index;
  return seriesValue(c.pressure[index].map(value=>[value]),year,0);
};
const priorSensitivitySelect=selectReservoir;
selectReservoir=function(id){
  const r=state.model.reservoirs.find(r=>r.id===id);
  if(r?.is_sensitivity)r.points.forEach((p,index)=>p.sensitivity_index=index);
  if(!r?.is_sensitivity){
    state.betaEnabled=false;state.zetaEnabled=false;
  }else if(siteCache.size){
    const mode=sensitivityState.data.mode;
    state.betaEnabled=mode[0]==='1';state.zetaEnabled=mode[1]==='1';
  }
  priorSensitivitySelect(id);
  siteControls();
  if($('sensitivityControls'))$('sensitivityControls').hidden=!r?.is_sensitivity;
  document.querySelectorAll('.percentiles button').forEach(b=>b.disabled=Boolean(r?.is_sensitivity&&sensitivityCase()));
};
const priorSensitivityRender=render;
render=function(){
  if(state.reservoir?.is_sensitivity){
    const params=sensitivityCase()?.parameters,config=sensitivityState.data?.configuration;
    state.rate=config?(config.alpha?config.rate:0):(params?.rate_mt_yr??1);state.duration=config?.years??params?.injection_years??20;
    state.betaRate=state.zetaRate=1;
    els.rate.value=config?.rate??state.rate;els.duration.value=injectionDurations.indexOf(state.duration);
    els.duration.setAttribute('aria-valuetext',state.duration+' years');
    if(!sitePending)$('siteState').textContent=siteLabel()+' · off wells inject zero. Pressure can travel from other wells.';
  }
  priorSensitivityRender();
  const expanded=state.reservoir?.is_sensitivity,c=expanded?sensitivityCase():null;
  document.querySelectorAll('.percentiles button').forEach(b=>b.disabled=Boolean(c));
  if(!expanded||!sensitivityState.data||!$('sensitivityDescription'))return;
  $('alphaStatus').textContent=state.year>state.duration?'SHUT':'ACTIVE';
  if(state.year>state.duration){
    if(state.betaEnabled)$('betaStatus').textContent='SHUT';
    if(state.zetaEnabled)$('zetaStatus').textContent='SHUT';
  }
  $('engineLabel').textContent=c?'OPM Flow · paired parameter experiment':'OPM Flow · expanded 60-run LHS';
  const description=c?`${sensitivityLabels[sensitivityState.parameter]} · ${sensitivityState.level}. Other inputs fixed at the reference setting. Dashed line: reference pressure.`:'Joint uncertainty: geology, fluids, relative permeability, capillary pressure and fault state. P10/P50/P90 are ascending quantiles across 60 runs.';
  $('sensitivityDescription').textContent=description;
  $('envelopeText').textContent=description+' Pressure is relative to each run’s initial state. Regional geothermal and methane-storage operations require separate models.';
  $('legendCaption').textContent=c?`Paired ${sensitivityState.level} · Δp (bar)`:`P${state.percentile} · expanded LHS`;
  $('pressureContext').textContent=c?`Paired ${sensitivityState.level} · year ${state.year}`:`P${state.percentile} · year ${state.year}`;
  $('rateOutput').textContent=`${state.rate} Mt/yr`;
  $('durationOutput').textContent=`${state.duration} yr`;
  $('faultCaption').textContent=c?`Fault state: ${c.parameters.fault_state}`:'Expanded LHS includes all three fault states';
  $('maxRate').textContent='Not assessed';
  $('injectionCost').textContent='Not assessed';
  $('productionCost').textContent='Not assessed';
  $('bindingConstraint').textContent='Pressure comparison';
  if(c){
    const ref=sensitivityState.data.paired.find(x=>x.parameter==='reference');
    const values=ref.pressure[state.selectedIndex],years=state.reservoir.times_years;
    const current=years.map(y=>pressureAt(state.reservoir.points[state.selectedIndex],y));
    // Shared scale for selected experiment and its matched reference.
    const max=Math.max(state.limit,...values,...current)*1.12,min=Math.min(0,...values,...current),span=max-min;
    const x=t=>34+t/60*276,y=v=>12+(max-v)/span*128;
    const path=series=>series.map((v,i)=>`${i?'L':'M'}${x(years[i])} ${y(v)}`).join('');
    els.chart.innerHTML=`<path d="${path(values)}" fill="none" stroke="#a0b5ca" stroke-width="2" stroke-dasharray="5 4"/><path d="${path(current)}" fill="none" stroke="#dec16b" stroke-width="2"/><text x="34" y="160" fill="#aaa" font-size="10">0</text><text x="285" y="160" fill="#aaa" font-size="10">60 yr</text><text x="3" y="15" fill="#aaa" font-size="10">${max.toFixed(1)}</text><text x="3" y="140" fill="#aaa" font-size="10">${min.toFixed(1)}</text>`;
    $('chartPercentile').textContent='Paired / reference';
    const cell=state.reservoir.points[state.selectedIndex],stop=c.parameters.injection_years;
    const atStop=pressureAt(cell,stop),atEnd=pressureAt(cell,60);
    const decay=atStop>0.001?`${(100*(atStop-atEnd)/atStop).toFixed(1)}% pressure reduction from year ${stop} to 60`:'Pressure reduction ratio unavailable at near-zero shut-in pressure';
    const referenceNow=seriesValue(values.map(v=>[v]),state.year,0),delta=pressureAt(cell)-referenceNow;
    $('sensitivityDescription').textContent=description+` Selected cell: ${delta>=0?'+':''}${delta.toFixed(2)} bar versus reference; ${decay}. Delivered CO₂: ${c.actual_injected_co2_mt.toFixed(2)} Mt total (285 bar well-pressure ceiling).`;
    if(state.layer!=='containment')$('mapTitle').textContent=`${layerLabels()[1]} · paired ${sensitivityState.level} · year ${state.year}`;
    $('pressureValue').textContent=`${pressureAt(cell)>=0?'+':''}${pressureAt(cell).toFixed(2)} bar`;
    if(state.layer!=='containment')$('sceneSurfaceCaption').textContent=`${layerLabels()[1]} · paired ${sensitivityState.level}`;
  }
};
if(state.model)populateReservoirs();
