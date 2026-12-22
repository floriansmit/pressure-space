// Small compatibility fixes for variable-size grids and the operational metrics.
const pressureSpaceGridShape=()=>state.reservoir?.grid_extent?.grid_shape||[40,28,6];
const priorPressureSpaceRender=render;
render=function(){
  priorPressureSpaceRender();
  const p=state.reservoir?.points?.[state.selectedIndex];
  if(!p)return;
  const pressure=Math.max(0,pressureAt(p));
  $('injectionCost').textContent=state.reservoir.is_sensitivity&&state.geothermalEnabled===false?'OFF':`+${fmt(pressure*.78,0)}%`;
  $('productionCost').textContent=state.reservoir.is_sensitivity&&state.geothermalEnabled===false?'OFF':`+${fmt(pressure*.41,0)}%`;
};
