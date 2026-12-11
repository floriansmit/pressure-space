// Regional operating scenarios are deterministic illustrative schedules.
const regionalState={data:null,scenario:'CO2_GEO',metric:'impact'};
const regionalPalette=['#487bc4','#75838b','#df895a'];
const originalPressurePalette=palettes.pressure;
const regionalReady=fetch('data/regional-operations.json?v=1',{cache:'no-store'}).then(r=>{
  if(!r.ok)throw Error('Regional operating results unavailable');return r.json();
});
function regionalCase(){return regionalState.data?.scenarios.find(c=>c.id===regionalState.scenario)}
function regionalReference(){
  const c=regionalCase();
  const id=c?.fluid==='methane'?'CH4_CYCLE':c?.id==='GEO_ONLY'?null:'CO2_GASSUM';
  return regionalState.data?.scenarios.find(c=>c.id===id);
}
function regionalValue(c,index,year){return c?seriesValue(c.pressure[index].map(v=>[v]),year,0):0}
const populateBeforeRegional=populateReservoirs;
populateReservoirs=async function(){
  await populateBeforeRegional();
  try{
    regionalState.data=await regionalReady;
    const r=regionalState.data.reservoir;
    if(!state.model.reservoirs.some(x=>x.id===r.id))state.model.reservoirs.push(r);
    if(!Array.from(els.reservoir.options).some(o=>o.value===r.id))els.reservoir.add(new Option(r.name,r.id));
    if(!$('regionalControls')){
      const panel=document.createElement('section');panel.id='regionalControls';panel.hidden=true;
      panel.innerHTML='<p class="eyebrow">Illustrative schedules · not site histories</p><label class="field-label">Regional operation<select class="field-select" id="regionalScenario"></select></label><label class="field-label">Pressure comparison<select class="field-select" id="regionalMetric"><option value="impact">Effect versus no-operation control</option><option value="difference">Difference from reference operation</option></select></label><p id="regionalDescription" style="font-size:12px;line-height:1.5"></p><p id="regionalQA" style="font-size:11px;line-height:1.5"></p>';
      els.reservoir.closest('label').after(panel);
      $('regionalScenario').innerHTML=regionalState.data.scenarios.map(c=>`<option value="${c.id}">${c.label}</option>`).join('');
      $('regionalScenario').value=regionalState.scenario;
      $('regionalScenario').onchange=e=>{regionalState.scenario=e.target.value;render()};
      $('regionalMetric').onchange=e=>{regionalState.metric=e.target.value;render()};
    }
    els.reservoir.value=r.id;selectReservoir(r.id);
  }catch(error){console.error(error);}
};
const pressureBeforeRegional=pressureAt;
pressureAt=function(point,year=state.year){
  if(!state.reservoir?.is_regional)return pressureBeforeRegional(point,year);
  const c=regionalCase(),reference=regionalReference();
  return regionalValue(c,point.regional_index,year)-(regionalState.metric==='difference'?regionalValue(reference,point.regional_index,year):0);
};
const rangesBeforeRegional=ranges;
ranges=function(){
  if(state.reservoir?.is_regional&&state.layer==='pressure'){
    const c=regionalCase(),ref=regionalReference();
    const extent=Math.max(.1,...regionalState.data.scenarios.filter(x=>x.fluid===c.fluid).map(x=>x.max_abs_bar))*(regionalState.metric==='difference'?2:1);
    return[-extent,extent];
  }
  return rangesBeforeRegional();
};
const selectBeforeRegional=selectReservoir;
selectReservoir=function(id){
  const regional=state.model.reservoirs.find(r=>r.id===id)?.is_regional;
  palettes.pressure=regional?regionalPalette:originalPressurePalette;
  if(regional){
    if(state.section.enabled)toggleSection(false);
    if(state.viewMode==='3d')setView('2d');
    if(['margin','co2','geothermal'].includes(state.layer)){
      state.layer='pressure';document.querySelectorAll('.layer-button').forEach(b=>b.classList.toggle('active',b.dataset.layer==='pressure'));
    }
    state.year=10.5;els.year.value='10.5';
  }
  selectBeforeRegional(id);
  if(regional)document.querySelectorAll('.percentiles button').forEach(b=>b.disabled=true);
  if($('regionalControls'))$('regionalControls').hidden=!regional;
  els.year.step=regional?'.5':'1';
  $('view3d').disabled=Boolean(regional);
  $('faultsToggle').disabled=Boolean(regional);
  document.querySelectorAll('.project-card').forEach(n=>n.hidden=Boolean(regional));
  const margin=document.querySelector('[data-layer="margin"]');if(margin)margin.disabled=Boolean(regional);
};
const renderProjectsBeforeRegional=renderProjects;
renderProjects=function(){
  if(!state.reservoir?.is_regional)return renderProjectsBeforeRegional();
  return regionalState.data.sites.map(site=>{
    const p=project(site),color=site.active_cell?'#d8c570':'#a3a6b0';
    return`<g class="regional-site" transform="translate(${p.x} ${p.y})"><circle r="6" fill="${color}" stroke="#101923"/><text x="9" y="-9" fill="${color}" font-size="10">${site.name}${site.active_cell?'':' (unsupported)'}</text><title>${site.name} · ${site.active_cell?'supported reference':'not simulated: unsupported horizons/domain'} · ${site.coordinate_source}</title></g>`;
  }).join('');
};
const renderFaultsBeforeRegional=renderFaults;
renderFaults=function(){return state.reservoir?.is_regional?'':renderFaultsBeforeRegional()};
const renderWellsBeforeRegional=renderWells;
renderWells=function(){
  if(!state.reservoir?.is_regional)return renderWellsBeforeRegional();
  if(!state.showWells)return'';
  return regionalCase().wells.map(w=>{
    const p=project(w),color=w.kind.includes('producer')?'#69a8e7':'#f39b6d';
    return`<g class="regional-well" transform="translate(${p.x} ${p.y})"><path d="M-4-4L4 4M-4 4L4-4" stroke="${color}" stroke-width="2"/><text x="8" y="12" fill="${color}" font-size="9">${w.name}</text><title>${w.site} · ${w.kind} · illustrative grid-cell completion</title></g>`;
  }).join('');
};
const renderMapBeforeRegional=renderMap;
renderMap=function(){
  renderMapBeforeRegional();
  if(state.reservoir?.is_regional)els.map.querySelectorAll('.project-marker.geothermal').forEach(n=>n.remove());
};
const tooltipBeforeRegional=showTooltip;
showTooltip=function(event,index){
  tooltipBeforeRegional(event,index);
  if(!state.reservoir?.is_regional)return;
  const p=state.reservoir.points[index],property=propertyValue(p);
  const unit=state.layer==='porosity'?'%':state.layer==='permeability'?'mD':'m';
  const headline=property==null?`${pressureAt(p).toFixed(3)} bar · deterministic pressure effect`:`${fmt(property,1)} ${unit} · reference geology`;
  els.tooltip.innerHTML=`<strong>${headline}</strong><span>Illustrative operation · year ${state.year} · ${fmt(p.depth_m,0)} m top depth</span>`;
};
const boundsBeforeRegional=reservoirBounds;
reservoirBounds=function(){
  const b=boundsBeforeRegional();
  if(!state.reservoir?.is_regional)return b;
  for(const s of regionalState.data.sites){b.minLon=Math.min(b.minLon,s.lon);b.maxLon=Math.max(b.maxLon,s.lon);b.minLat=Math.min(b.minLat,s.lat);b.maxLat=Math.max(b.maxLat,s.lat)}
  return b;
};
const renderBeforeRegional=render;
render=function(){
  renderBeforeRegional();
  if(!state.reservoir?.is_regional)return;
  const c=regionalCase(),reference=regionalReference(),p=state.reservoir.points[state.selectedIndex];
  document.querySelectorAll('.percentiles button').forEach(b=>b.disabled=true);
  $('engineLabel').textContent=`OPM Flow · illustrative ${c.fluid==='methane'?'methane/water':'CO₂/brine'} · 60 years`;
  $('provenance').textContent='Illustrative operations · deterministic simulation';
  $('depthScreen').textContent='Regional pressure grid includes shallow geothermal cells. CO₂ injectors screened separately.';
  $('legendCaption').textContent='Signed pressure effect · deterministic · bar';
  $('mapTitle').textContent=`${layerLabels()[1]} · illustrative · year ${state.year}`;
  $('pressureContext').textContent=`Year ${state.year} · ${regionalState.metric==='difference'?'versus reference operation':'versus no-operation control'}`;
  $('pressureValue').textContent=`${pressureAt(p)>=0?'+':''}${pressureAt(p).toFixed(3)} bar`;
  $('faultCaption').textContent='Regional faults are not parameterized in these operating scenarios';
  $('faultsStatus').textContent='Not modeled regionally';
  $('wellsStatus').textContent=`${c.wells.length} illustrative completions`;
  $('maxRate').textContent='Not assessed';$('injectionCost').textContent='Not assessed';$('productionCost').textContent='Not assessed';
  $('marginValue').textContent='Not assessed';
  $('bindingConstraint').textContent='Illustrative pressure response';
  $('envelopeTitle').textContent='Illustrative regional operating comparison';
  $('budgetCaption').textContent='Signed pressure response; operational headroom has not been calibrated.';
  $('budgetValue').textContent='—';$('budgetBar').style.width='0%';
  $('chartPercentile').textContent='Scenario / reference';
  let description=c.fluid==='methane'?`Ideal dry-methane gas/water model. ${c.gas_rate/1e6} million Sm³/day: 182.5 days injection then 182.5 days withdrawal, repeated for 20 model years; shut-in to year 60. Synthetic cushion gas; no CO₂/methane mixing.`:
    `${c.co2_rate?`${c.co2_rate} Mt CO₂/year at Gassum for 20 years. `:''}${c.geo_rate?`Each of three doublets: ${c.geo_rate/24} m³/hour production, ${100*c.reinjection}% reinjection for 30 years. `:''}Edge pore-volume factor ${c.boundary??1}. Isothermal pressure model; no cooling prediction.`;
  description+=` Dashed curve: ${reference?.label??'no-operation control'}. Effective geothermal separation is 5 km. All schedules and placements are illustrative.`;
  $('regionalDescription').textContent=description;
  const totals=c.qa.well_surface_totals;
  const sum=prefix=>Object.entries(totals).filter(([key])=>key.startsWith(prefix)).reduce((v,[,q])=>v+q,0);
  $('regionalQA').textContent=c.fluid==='methane'?`Recorded methane: ${(sum('WGIT:')/1e6).toFixed(1)} million Sm³ injected, ${(sum('WGPT:')/1e6).toFixed(1)} million Sm³ withdrawn. Synthetic initial gas bank: ${(c.qa.initial_surface_inventory_sm3.G/1e9).toFixed(2)} billion Sm³ (not measured capacity).`:`Recorded CO₂: ${(sum('WGIT:')*1.868433/1e9).toFixed(2)} Mt; water: ${(sum('WWIT:')/1e6).toFixed(2)} million m³ injected, ${(sum('WWPT:')/1e6).toFixed(2)} million m³ produced.`;
  $('envelopeText').textContent=description;
  const years=state.reservoir.times_years,selected=years.map(y=>pressureAt(p,y));
  const ref=years.map(y=>regionalState.metric==='difference'?0:regionalValue(reference,p.regional_index,y));
  const hi=Math.max(.01,...selected,...ref)*1.1,lo=Math.min(0,...selected,...ref)*1.1,span=hi-lo;
  const x=t=>34+t/60*276,y=v=>12+(hi-v)/span*128;
  const path=values=>`M${x(0)} ${y(0)} `+values.map((v,i)=>`L${x(years[i])} ${y(v)}`).join('');
  els.chart.innerHTML=`<line x1="34" y1="${y(0)}" x2="310" y2="${y(0)}" stroke="#71808c" opacity=".5"/><path d="${path(ref)}" fill="none" stroke="#9cb8d5" stroke-width="2" stroke-dasharray="5 4"/><path d="${path(selected)}" fill="none" stroke="#dec16b" stroke-width="2"/><text x="2" y="15" fill="#aaa" font-size="10">${hi.toFixed(2)}</text><text x="2" y="140" fill="#aaa" font-size="10">${lo.toFixed(2)}</text><text x="34" y="160" fill="#aaa" font-size="10">0</text><text x="280" y="160" fill="#aaa" font-size="10">60 yr</text>`;
};
if(state.model)populateReservoirs();
