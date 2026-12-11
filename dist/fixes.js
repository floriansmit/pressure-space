// Small compatibility fixes for variable-size grids and the operational metrics.
const pressureSpaceGridShape=()=>state.reservoir?.grid_extent?.grid_shape||[40,28,6];
surfaceRows=function(points){
  const rows=[]; let row=[];
  points.slice().sort((a,b)=>(a.grid_j-b.grid_j)||(a.grid_i-b.grid_i)).forEach((point,index)=>{
    if(row.length&&point.grid_j!==row[0].point.grid_j){rows.push(row);row=[]}
    row.push({point,index});
  });
  if(row.length)rows.push(row);
  return rows.map(items=>{const cols=new Map();items.forEach(item=>cols.set(item.point.grid_i,item));return cols});
};
const priorPressureSpaceRender=render;
render=function(){
  priorPressureSpaceRender();
  const p=state.reservoir?.points?.[state.selectedIndex];
  if(!p)return;
  const pressure=Math.max(0,pressureAt(p));
  $('injectionCost').textContent=`+${fmt(pressure*.78,0)}%`;
  $('productionCost').textContent=`+${fmt(pressure*.41,0)}%`;
};
