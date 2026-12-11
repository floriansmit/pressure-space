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
  const totalRate=baseRate+(state.betaEnabled?state.betaRate:0)+(state.zetaEnabled?state.zetaRate:0), injectedMt=Math.max(0,totalRate*duration), storedMt=injectedMt*safeFraction;
  const wells=reservoir.id==='bunter_sandstone'?2:3, capexM=wells*(3.8+.0023*depth);
  const energyKwhPerT=7+4.5*totalRate+8*(economicsState.viscosity-1)+4*(1-geologyScore);
  const powerOpexM=injectedMt*energyKwhPerT*economicsState.electricityPrice/1000;
  const handlingOpexM=storedMt*(3.5+3*(1-geologyScore));
  const opexM=powerOpexM+handlingOpexM, revenueM=storedMt*economicsState.co2Value, profitM=revenueM-capexM-opexM;
  return {depth,geologyScore,safeFraction,injectedMt,storedMt,capexM,opexM,revenueM,profitM,energyKwhPerT,duration,totalRate,pressure};
}
let skejbyComparison;
function renderSkejby(){
  $('skejbyPanel').hidden=state.reservoir?.id!=='gassum';
  if(!skejbyComparison)return;
  const selected=economicsCase();
  $('skejbyRunLabel').hidden=Boolean(selected);
  const runId=selected?.run_id||$('skejbyRun').value;
  const impact=runId?skejbyComparison.cases[runId]:skejbyComparison.quantiles[state.percentile];
  if(!impact)return;
  const label=runId?`${runId} · ${impact.years} years`:`60-run LHS · P${state.percentile} of each pumping metric`;
  const cost=impact.extra_kwh*economicsState.electricityPrice;
  const signed=(value,digits)=>value.toLocaleString('en-GB',{signDisplay:'exceptZero',minimumFractionDigits:digits,maximumFractionDigits:digits});
  $('skejbyImpact').textContent=`${label} · ${signed(impact.mean_kw,2)} kW average · ${signed(impact.extra_kwh/1000,1)} MWh over operation · ${signed(cost,0)} € electricity cost change.`;
}
fetch('data/skejby-cases.json').then(response=>{
  if(!response.ok)throw Error('Missing comparison');
  return response.json();
}).then(data=>{
  skejbyComparison=data;
  const selector=$('skejbyRun');
  for(const id of Object.keys(data.cases).filter(id=>id.startsWith('LHS_')))selector.add(new Option(id,id));
  selector.addEventListener('change',renderSkejby);
  renderSkejby();
})
  .catch(()=>{$('skejbyImpact').textContent='Matched run data unavailable.'});
function renderEconomics(){
  const result=calculateEconomics();if(!result)return;
  renderSkejby();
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
