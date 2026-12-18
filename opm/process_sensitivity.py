"""Export expanded ensemble and paired sensitivities for the browser."""
import hashlib
import json
import re
from pathlib import Path
import numpy as np
try:
    from opm.io.ecl import ERst, ESmry
except ModuleNotFoundError:
    from resdata.resfile import ResdataFile as ERst
    from resdata.summary import Summary as ESmry

ROOT=Path('opm/lhs-project-connectivity-v4')
OUT=Path('dist/data/sensitivity-pressure.json')
YEARS=[1,5,10,15,20,25,30,35,40,45,50,55,60]


def main():
    manifest=json.loads((ROOT/'manifest.json').read_text())
    model=json.loads(Path('dist/data/pressure-model.json').read_text())
    base=next(r for r in model['reservoirs'] if r['id']=='gassum')
    geo=json.loads(Path('opm/data/gassum-geological-grid.json').read_text())
    nx,ny,nz=geo['nx'],geo['ny'],geo['nz']
    active=np.tile(np.array(geo['active'],bool),nz)
    points=[{k:v for k,v in p.items() if not (k.startswith('scenario_') or k in ('pressure_bar','co2_saturation'))} for p in base['points']]
    indices=[p['grid_j']*nx+p['grid_i'] for p in points]
    samples=[];paired=[];qa=[]
    for case in manifest['cases']:
        name=case['run_id'];folder=ROOT/name
        marker=json.loads((folder/'success.json').read_text())
        digest=hashlib.sha256((folder/(name+'.DATA')).read_bytes()).hexdigest()
        if marker['returncode'] or marker['deck_sha256']!=digest or digest!=case['deck_sha256']:raise ValueError(name+' invalid completion/hash')
        rst=ERst(str(folder/'output'/(name+'.UNRST')))
        def expand(value):
            values=np.asarray(value,dtype=float)
            if not np.isfinite(values).all():raise ValueError(name+' nonfinite')
            if values.size==active.size:return values.reshape(nz,ny*nx)
            if values.size!=active.sum():raise ValueError(name+' active count')
            full=np.zeros(active.size);full[active]=values
            return full.reshape(nz,ny*nx)
        def get_pressure(report):
            if hasattr(rst, 'iget_named_kw'):
                return rst.iget_named_kw('PRESSURE', report).numpy_view().copy()
            return rst['PRESSURE', report]
        initial=expand(get_pressure(0))
        pressure=np.stack([(expand(get_pressure(year))-initial).mean(axis=0)[indices] for year in YEARS])
        if case['group']=='expanded_lhs':samples.append(pressure)
        else:paired.append(dict(run_id=name,parameter=case['parameter'],level=case['level'],parameters=case['parameters'],pressure=pressure.T.round(5).tolist()))
        summary=ESmry(str(folder/'output'/(name+'.SMSPEC')))
        injection={}
        for key in summary.keys():
            if key.startswith('WGIT:'):
                values = summary.numpy_vector(key) if hasattr(summary, 'numpy_vector') else summary[key]
                injection[key] = float(values[-1])
        if not all(np.isfinite(injection.get("WGIT:"+w,0)) and injection.get("WGIT:"+w,0)>0 for w in ("INJ1","VOLDUM","THORNING")):raise ValueError(name+' no actual gas injection')
        density=re.search(r'The surface density of CO2 is ([0-9.]+)',(folder/'flow.log').read_text())
        if not density:raise ValueError(name+' missing CO2 surface density')
        actual_mass=sum(injection.values())*float(density.group(1))/1e9
        if case['group']=='paired':paired[-1]['actual_injected_co2_mt']=actual_mass
        qa.append(dict(run_id=name,actual_gas_injection_sm3=injection,actual_injected_co2_mt=actual_mass,maximum_pressure_change_bar=float(pressure.max()),deck_sha256=digest))
    quantiles=np.quantile(samples,[.1,.5,.9],axis=0).transpose(2,1,0)
    for p,q in zip(points,quantiles):p['pressure_bar']=q.round(5).tolist()
    reservoir=dict(id='gassum_expanded',name='Gassum · expanded sensitivity',assessment_type='deep_geothermal',is_opm_result=True,is_lhs=True,is_sensitivity=True,
                   reference_injector={k:base['storage_projects'][0][k] for k in ('lon','lat')},ensemble_size=len(samples),times_years=YEARS,points=points)
    result=dict(reservoir=reservoir,paired=paired,ranges=manifest['ranges'],reference=manifest['reference'],qa=qa,
                methodology='Ascending cell-wise quantiles of layer-averaged pressure changes, relative to each run initial state. Paired cases change one parameter only. No corner double multiplication. Drainage Corey curves; no hysteresis. Illustrative uncalibrated ranges.',
                unresolved=['Regional geothermal operating histories and doublet geometry','Stenlille methane PVT, cushion gas and cycling schedule','Verified coordinates and domain coverage for all regional sites'])
    OUT.write_text(json.dumps(result,separators=(',',':'),allow_nan=False))
    print(f'Exported {len(samples)} LHS + {len(paired)} paired cases; verified positive actual injection in all {len(qa)} cases')


if __name__=='__main__':main()
