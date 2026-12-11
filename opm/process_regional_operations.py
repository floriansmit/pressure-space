"""Export matched-control regional pressure effects and operating QA."""
import hashlib
import json
from pathlib import Path
import numpy as np
from opm.io.ecl import ERst, ESmry

ROOT=Path('opm/lhs-project-regional-operations')
GRID=Path('opm/data/regional-operations-grid.json')
OUTPUT=Path('dist/data/regional-operations.json')


def main():
    manifest=json.loads((ROOT/'manifest.json').read_text());g=json.loads(GRID.read_text())
    if hashlib.sha256(GRID.read_bytes()).hexdigest()!=manifest['grid_sha256']:raise ValueError('Grid changed')
    nx,ny,nz=g['nx'],g['ny'],g['nz'];n=nx*ny
    active=np.array(g['active'],bool);mask=np.tile(active,nz)
    restarts={};qa={}
    def field(r,step):
        values=np.array(r['PRESSURE',step],dtype=float)
        if not np.isfinite(values).all():raise ValueError('Nonfinite pressure')
        if values.size==n*nz:return values.reshape(nz,n)[:,active].mean(axis=0)
        if values.size!=mask.sum():raise ValueError('Active grid mismatch')
        full=np.zeros(n*nz);full[mask]=values
        return full.reshape(nz,n)[:,active].mean(axis=0)
    for c in manifest['cases']:
        folder=ROOT/c['id'];marker=json.loads((folder/'success.json').read_text())
        digest=hashlib.sha256((folder/(c['id']+'.DATA')).read_bytes()).hexdigest()
        if marker['returncode'] or digest!=marker['deck_sha256'] or digest!=c['deck_sha256']:raise ValueError('Incomplete or changed case '+c['id'])
        r=ERst(str(folder/'output'/(c['id']+'.UNRST')))
        restarts[c['id']]=np.stack([field(r,step) for step in range(121)])
        summary=ESmry(str(folder/'output'/(c['id']+'.SMSPEC')))
        keys=set(summary.keys());totals={}
        for key in keys:
            if key.startswith(('WGIT:','WGPT:','WWIT:','WWPT:')):totals[key]=float(summary[key][-1])
        balance={};initial_stock={}
        for phase in ('G','W'):
            inventory=np.array(summary[f'F{phase}IP'],dtype=float)
            injected=np.array(summary[f'F{phase}IT'],dtype=float)
            produced=np.array(summary[f'F{phase}PT'],dtype=float)
            stock=inventory-injected+produced
            initial_stock[phase]=float(stock[0])
            denominator=max(float(np.max(np.abs(inventory))),float(injected.max()),float(produced.max()),1.)
            balance[phase]=float(np.max(np.abs(stock-stock[0]))/denominator)
        if c.get('co2_rate') and totals.get('WGIT:CO2GAS',0)<=0:raise ValueError('No CO2 injected')
        if c.get('geo_rate'):
            for prefix in ('THI','AAR','CPH'):
                if totals.get('WWPT:'+prefix+'P',0)<=0 or totals.get('WWIT:'+prefix+'I',0)<=0:raise ValueError('Missing doublet circulation '+prefix)
        if c.get('gas_rate') and (totals.get('WGIT:STENCH4',0)<=0 or totals.get('WGPT:STENCH4',0)<=0):raise ValueError('Methane well did not cycle')
        if max(balance.values())>.01:raise ValueError('Inventory balance diagnostic >1% in '+c['id'])
        qa[c['id']]=dict(well_surface_totals=totals,initial_surface_inventory_sm3=initial_stock,inventory_balance_fraction=balance,deck_sha256=digest)
    points=[]
    for k in np.flatnonzero(active):
        points.append(dict(lon=g['longitude'][k],lat=g['latitude'][k],depth_m=g['top_depth_m'][k],
                           thickness_m=g['gross_thickness_m'][k],porosity=g['porosity'][k],permeability_md=g['permeability_md'][k],
                           grid_i=int(k%nx),grid_j=int(k//nx),regional_index=len(points)))
    scenarios=[]
    for c in manifest['cases']:
        if c.get('control'):continue
        control=restarts[c['control_id']]
        if not np.array_equal(restarts[c['id']][0],control[0]):raise ValueError('Initial states differ')
        impact=restarts[c['id']][1:]-control[1:]
        case=dict(c)
        case['wells']=[dict(w,lon=g['longitude'][(w['j']-1)*nx+w['i']-1],lat=g['latitude'][(w['j']-1)*nx+w['i']-1]) for w in c['wells']]
        scenarios.append(dict(**case,pressure=impact.T.round(5).tolist(),max_abs_bar=float(np.abs(impact).max()),qa=qa[c['id']]))
    supported=[s['name'] for s in g['sites'] if s['active_cell']]
    result=dict(reservoir=dict(id='area_c_operations',name='Area C · illustrative regional operations',assessment_type='deep_geothermal',
                               is_regional=True,is_lhs=True,is_opm_result=True,ensemble_size=1,points=points,times_years=[.5*i for i in range(1,121)],
                               reference_injector=next(dict(lon=s['lon'],lat=s['lat']) for s in g['sites'] if s['name']=='Gassum')),
                scenarios=scenarios,sites=g['sites'],qa=qa,grid_shape=[nx,ny,nz],supported_sites=supported,
                assumptions=dict(illustrative=True,geothermal_flow_m3_hour=100,geothermal_operating_years=30,co2_mt_year=1,co2_injection_years=20,
                                 methane_half_cycle_days=182.5,methane_active_years=20,model_year_days=365,
                                 methane_pvt='Ideal dry methane Z=1 at 60 C; constant viscosity 0.015 cP, no dissolution; synthetic gas bank SGAS=.35 in one 5 km cell, top two layers.',
                                 geothermal='Pressure-only doublets; 5 km effective separation; no cooling or thermal breakthrough. Rates are surface volumes.',
                                 pressure='Signed six-layer arithmetic mean p(operation,t) - p(no-operation control,t), using identical initial states and matched fluid/edge support.',
                                 boundaries='Closed external faces; edge PV factor 1 or 100. No mapped regional fault multipliers.',support_rule=g['support_rule']),
                limitations=g['limitations'])
    OUTPUT.write_text(json.dumps(result,separators=(',',':'),allow_nan=False),encoding='utf-8')
    print('Exported',len(scenarios),'scenarios,',len(points),'cells, 120 half-year outputs')
    print('Maximum inventory balance diagnostic:',max(max(v['inventory_balance_fraction'].values()) for v in qa.values()))


if __name__=='__main__':main()
