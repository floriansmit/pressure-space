// Transparent site-screen economics: directional comparison, not a valuation model.
const economicsState={co2Value:85,electricityPrice:.12,viscosity:1};
const clamp=(value,lo,hi)=>Math.max(lo,Math.min(hi,value));
const mean=values=>values.reduce((sum,value)=>sum+value,0)/Math.max(values.length,1);
const money=value=>`${value<0?'−':'+'}€${Math.abs(value).toFixed(1)}M`;
const economicsCase=()=>state.reservoir?.is_sensitivity&&typeof sensitivityCase==='function'?sensitivityCase():null;
function economicsInputs(){
  economicsState.co2Value=Math.max(0,Number($('co2ValueInput').value)||0);
  economicsState.electricityPrice=Math.max(0,Number($('electricityPriceInput').value)||0);
  economicsState.viscosity=clamp(Number($('viscosityInput').value)||1,.8,2.5);
}
function calculateEconomics(){
  const reservoir=state.reservoir;if(!reservoir)return null;
  economicsInputs();
  const points=reservoir.points, percentile=state.percentile;
  const depth=mean(points.map(p=>p.depth_m+p.thickness_m/2));
  const permeability=mean(points.map(p=>propertyValue(p,percentile,'permeability')));
  const porosity=mean(points.map(p=>propertyValue(p,percentile,'porosity')))/100;
  const thickness=mean(points.map(p=>propertyValue(p,percentile,'thickness')));
  const permeabilityScore=clamp((Math.log10(Math.max(permeability,1))-Math.log10(50))/(Math.log10(1200)-Math.log10(50)),0,1);
  const porosityScore=clamp((porosity-.1)/.2,0,1);
  const thicknessScore=clamp((thickness-20)/220,0,1);
  const depthScore=clamp(depth/1800,0,1);
  const geologyScore=.45*permeabilityScore+.25*porosityScore+.2*thicknessScore+.1*depthScore;
  const representative=points[Math.floor(points.length/2)], pressure=state.layer==='pressure'?Math.max(0,pressureAt(representative)):0;
  const pressureFactor=clamp(1-pressure/Math.max(state.limit,1)*.18,.68,1);
  const safeFraction=clamp(.42+.48*geologyScore*pressureFactor,.35,.9);
  const c=economicsCase(), baseRate=Number(c?.parameters?.rate_mt_yr??state.rate), duration=Number(c?.parameters?.injection_years??state.duration);
  const totalRate=baseRate+(reservoir.is_sensitivity&&state.betaEnabled?state.betaRate:0)+(reservoir.is_sensitivity&&state.zetaEnabled?state.zetaRate:0), injectedMt=Math.max(0,totalRate*duration), storedMt=injectedMt*safeFraction;
  const wells=reservoir.is_sensitivity?Number(state.alphaEnabled!==false)+Number(state.betaEnabled)+Number(state.zetaEnabled):2, capexM=wells*(3.8+.0023*depth);
  const energyKwhPerT=7+4.5*totalRate+8*(economicsState.viscosity-1)+4*(1-geologyScore);
  const powerOpexM=injectedMt*energyKwhPerT*economicsState.electricityPrice/1000;
  const handlingOpexM=storedMt*(3.5+3*(1-geologyScore));
  const opexM=powerOpexM+handlingOpexM, revenueM=storedMt*economicsState.co2Value, profitM=revenueM-capexM-opexM;
  return {depth,geologyScore,safeFraction,injectedMt,storedMt,capexM,opexM,revenueM,profitM,energyKwhPerT,duration,totalRate,pressure};
}
let plantId=null;
const signedMwh=n=>n.toLocaleString('en-GB',{maximumFractionDigits:2,signDisplay:'exceptZero'});
function plantSamples(){
  return Object.entries(sensitivityState.data.power)
    .filter(([id])=>id.startsWith('LHS_'))
    .map(([id,row])=>({id,value:row[plantId]/1000}))
    .sort((a,b)=>a.value-b.value||a.id.localeCompare(b.id));
}
function plantOptions(keep){
  const list=plantSamples(),sort=$('plantSort').value;
  const rows=list.map((run,i)=>({...run,rank:i+1}));
  if(sort==='id')rows.sort((a,b)=>a.id.localeCompare(b.id));
  if(sort==='desc')rows.reverse();
  const c=economicsCase();
  const options=c?[[c.run_id,'Paired · '+c.run_id]]:[['','Ensemble · P'+state.percentile]];
  for(const row of rows)options.push([row.id,`#${row.rank} · ${row.id} · ${signedMwh(row.value)} MWh`]);
  const selector=$('plantRun');
  selector.innerHTML=options.map(([id,text])=>`<option value="${id}">${text}</option>`).join('');
  selector.value=keep??options[0][0];
}
function openPlant(id){
  const plant=heatPlants().find(p=>p.id===id);
  if(!plant||state.geothermalEnabled===false||!sensitivityState.data?.power||sitePending)return;
  plantId=id;
  $('plantName').textContent=plant.name;
  $('plantContext').textContent=(id==='AAR'?'Modelled doublet':'Hypothetical doublet')+' · Injecting at '+siteLabel();
  plantOptions();
  $('plantDialog').showModal();
  drawPlant();
}
function drawPlant(){
  if(!$('plantDialog').open)return;
  const list=plantSamples(),id=$('plantRun').value;
  const q=(list.length-1)*state.percentile/100;
  const percentile=list[Math.floor(q)].value+(q%1)*(list[Math.ceil(q)].value-list[Math.floor(q)].value);
  const run=sensitivityState.data.power[id],mwh=run?run[plantId]/1000:percentile;
  const years=run?.years??sensitivityState.data.power[list[0].id].years;
  const cost=mwh*1000*economicsState.electricityPrice;
  const stats=[['Energy',signedMwh(mwh)+' MWh'],['Mean load',signedMwh(mwh*1000/(8760*years))+' kW'],
    ['Cost',cost.toLocaleString('en-GB',{style:'currency',currency:'EUR',maximumFractionDigits:0,signDisplay:'exceptZero'})]];
  $('plantStats').innerHTML=stats.map(([label,value])=>`<div><small>${label}</small><strong>${value}</strong></div>`).join('');
  const rank=list.filter(p=>p.value<=mwh).length;
  $('plantRank').textContent=`${id||'P'+state.percentile} · ${years} years · ${rank} of ${list.length} LHS runs at or below this change`;
  const svg=$('plantPlot'),width=Math.max(270,Math.round(svg.getBoundingClientRect().width)),left=44,right=width-24,top=14,bottom=178;
  const lo=Math.min(list[0].value,mwh,0),hi=Math.max(list.at(-1).value,mwh,0);
  const raw=Math.max(0.001,(hi-lo)/Math.max(2,Math.floor((right-left)/68)));
  const unit=10**Math.floor(Math.log10(raw)),step=unit*[1,2,2.5,5,10].find(v=>v*unit>=raw);
  const low=Math.floor(lo/step),high=Math.max(low+1,Math.ceil(hi/step));
  const x=v=>left+(right-left)*(v/step-low)/(high-low),y=f=>bottom-(bottom-top)*f;
  svg.setAttribute('viewBox',`0 0 ${width} 228`);
  let ticks='';
  for(let i=low;i<=high;i++)ticks+=`<text x="${x(i*step)}" y="197" text-anchor="middle">${+(i*step).toFixed(4)}</text>`;
  for(const f of [0,.25,.5,.75,1])ticks+=`<path d="M${left} ${y(f)}H${right}" stroke="#36434e"/><text x="37" y="${y(f)+4}" text-anchor="end">${100*f}%</text>`;
  const path=list.map((p,i)=>`H${x(p.value)}V${y((i+1)/list.length)}`).join('');
  svg.innerHTML=`<g fill="#c1cbd4" font-size="12">${ticks}<text x="${(left+right)/2}" y="220" text-anchor="middle">Electricity change (MWh)</text></g>
    <path d="M${x(0)} ${top}V${bottom}" stroke="#a9b5c3" stroke-dasharray="3 4"/>
    <path d="M${left} ${bottom}${path}H${right}" stroke="#80d6ca" fill="none" stroke-width="2.2"/>
    <path d="M${left} ${y(rank/list.length)}H${x(mwh)}V${bottom}" fill="none" stroke="#ebcc77" stroke-dasharray="4 3"/>
    <circle cx="${x(mwh)}" cy="${y(rank/list.length)}" r="5" fill="#ffdb83" stroke="#141a20"/>`;
  $('plantSummary').textContent=`${list.filter(p=>p.value<0).length} of ${list.length} runs saved electricity · €${economicsState.electricityPrice.toFixed(3)}/kWh`;
}
$('plantSort').addEventListener('change',()=>{plantOptions($('plantRun').value);drawPlant()});
$('plantRun').addEventListener('change',drawPlant);
window.addEventListener('resize',drawPlant);
function plantClick(e){
  const marker=e.target.closest('[data-plant]');
  if(marker){e.preventDefault();openPlant(marker.dataset.plant)}
}
$('plantButtons').addEventListener('click',plantClick);
els.map.addEventListener('click',plantClick);
els.map.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' ')plantClick(e)});
function renderPlantLinks(){
  $('plantLinks').hidden=!state.reservoir?.is_sensitivity||state.geothermalEnabled===false;
  if(!$('plantLinks').hidden&&!$('plantButtons').innerHTML)
    $('plantButtons').innerHTML=heatPlants().map(p=>`<button type="button" data-plant="${p.id}">${p.name}</button>`).join('');
}
function renderEconomics(){
  const result=calculateEconomics();if(!result)return;
  renderPlantLinks();
  $('economicsQuality').textContent=`${(result.geologyScore*100).toFixed(0)}% geology`;
  $('econInjected').textContent=`${result.injectedMt.toFixed(1)} Mt`;
  $('econStored').textContent=`${result.storedMt.toFixed(1)} Mt · ${(result.safeFraction*100).toFixed(0)}%`;
  $('econCapex').textContent=money(-result.capexM);
  $('econOpex').textContent=money(-result.opexM);
  $('econRevenue').textContent=money(result.revenueM);
  $('econProfit').textContent=money(result.profitM);
  $('economicsNarrative').textContent=`Avg. completion depth ${result.depth.toFixed(0)} m · ${result.energyKwhPerT.toFixed(1)} kWh/t pumping · ${result.duration} yr at ${result.totalRate.toFixed(1)} Mt/yr. Lower-quality geology reduces safely stored CO₂; higher viscosity increases electricity OPEX.`;
}
const priorEconomicsRender=render;
render=function(){priorEconomicsRender();renderEconomics();};
['co2ValueInput','electricityPriceInput','viscosityInput'].forEach(id=>$(id).addEventListener('input',render));
if(state.model)renderEconomics();
