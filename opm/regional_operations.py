"""Illustrative Area C geothermal/CO2 and separate methane-storage scenarios.

All schedules are assumptions, never site histories. Run in Ubuntu with OPM.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from build_deck import corner_point_geometry, keyword_values

ROOT=Path('opm/lhs-project-regional-operations')
GRID=Path('opm/data/regional-operations-grid.json')
CONFIGS=[
    dict(id='CO2_CONTROL',label='CO2/brine no-operation control',fluid='co2',control=True),
    dict(id='CO2_GASSUM',label='Gassum CO2 only',fluid='co2',co2_rate=1.,control_id='CO2_CONTROL'),
    dict(id='GEO_ONLY',label='Three geothermal doublets only',fluid='co2',geo_rate=2400.,reinjection=1.,control_id='CO2_CONTROL'),
    dict(id='CO2_GEO',label='Gassum CO2 + geothermal reference',fluid='co2',co2_rate=1.,geo_rate=2400.,reinjection=1.,control_id='CO2_CONTROL'),
    dict(id='CO2_GEO_HIGH',label='CO2 + geothermal at 200 m3/hour per doublet',fluid='co2',co2_rate=1.,geo_rate=4800.,reinjection=1.,control_id='CO2_CONTROL'),
    dict(id='CO2_GEO_90',label='CO2 + geothermal with 90% reinjection',fluid='co2',co2_rate=1.,geo_rate=2400.,reinjection=.9,control_id='CO2_CONTROL'),
    dict(id='CO2_CONTROL_PERIM',label='CO2/brine control with active-perimeter PV x100',fluid='co2',control=True,boundary=100.),
    dict(id='CO2_GEO_PERIM',label='CO2 + geothermal with active-perimeter PV x100',fluid='co2',co2_rate=1.,geo_rate=2400.,reinjection=1.,boundary=100.,control_id='CO2_CONTROL_PERIM'),
    dict(id='CH4_CONTROL',label='Methane/water no-operation control',fluid='methane',control=True),
    dict(id='CH4_CYCLE',label='Stenlille methane cycling: 1 million Sm3/day',fluid='methane',gas_rate=1e6,control_id='CH4_CONTROL'),
    dict(id='CH4_LOW',label='Stenlille methane cycling: 0.5 million Sm3/day',fluid='methane',gas_rate=.5e6,control_id='CH4_CONTROL'),
    dict(id='CH4_HIGH',label='Stenlille methane cycling: 2 million Sm3/day',fluid='methane',gas_rate=2e6,control_id='CH4_CONTROL'),
]


def sites_and_wells(g,c):
    sites={s['name']:s for s in g['sites']}
    wells=[]
    def add(name,site,phase,kind,i=None,j=None,k2=6):
        if not site['active_cell']:raise ValueError(f"Unsupported site: {site['name']}")
        wells.append(dict(name=name,site=site['name'],i=i or site['i'],j=j or site['j'],phase=phase,kind=kind,k2=k2))
    if c.get('co2_rate'):
        if not sites['Gassum']['co2_eligible']:raise ValueError('Gassum fails CO2 screen')
        add('CO2GAS',sites['Gassum'],'GAS','co2_injector')
    if c.get('geo_rate'):
        for code,name in [('THI','Thisted geothermal'),('AAR','Aarhus geothermal'),('CPH','Copenhagen/Amager geothermal')]:
            s=sites[name]
            # Coarse-grid doublet: closest different supported cell, preferentially east.
            k=(s['j']-1)*g['nx']+s['i']-1
            choices=[q for q,on in enumerate(g['active']) if on and q!=k]
            q=min(choices,key=lambda q:(g['x_m'][q]-g['x_m'][k]-5000)**2+(g['y_m'][q]-g['y_m'][k])**2)
            separation=float(np.hypot(g['x_m'][q]-g['x_m'][k],g['y_m'][q]-g['y_m'][k]))
            if separation>15000:raise ValueError('No supported reinjection neighbour within 15 km')
            add(code+'P',s,'WATER','geothermal_producer')
            add(code+'I',s,'WATER','geothermal_injector',q%g['nx']+1,q//g['nx']+1)
            wells[-1]['effective_doublet_separation_m']=separation
    if c.get('gas_rate'):add('STENCH4',sites['Stenlille'],'GAS','methane_cycle',k2=2)
    return wells


def build(c,g):
    nx,ny,nz=g['nx'],g['ny'],g['nz'];n=nx*ny
    top=np.array(g['top_depth_m']);gross=np.array(g['gross_thickness_m'])
    coord,zcorn=corner_point_geometry(top.tolist(),gross.tolist(),nx,ny,nz,5000,5000)
    wells=sites_and_wells(g,c)
    def keyword(name,values):return name+'\n'+keyword_values(np.asarray(values).ravel().tolist())+' /\n'
    grid=keyword('COORD',coord)+keyword('ZCORN',zcorn)
    for key,values in [('ACTNUM',g['active']),('PORO',g['porosity']),('NTG',g['ntg']),('PERMX',g['permeability_md']),('PERMY',g['permeability_md']),('PERMZ',np.array(g['permeability_md'])*.1)]:
        grid+=keyword(key,np.tile(values,nz))
    multiplier=c.get('boundary',1)
    active=np.array(g['active'],dtype=bool).reshape(ny,nx)
    padded=np.pad(active,1,constant_values=False)
    interior=(padded[:-2,1:-1]&padded[2:,1:-1]&padded[1:-1,:-2]&padded[1:-1,2:])
    perimeter=np.argwhere(active & ~interior)
    edge_records='\n'.join(f'PORV {multiplier} {i+1} {i+1} {j+1} {j+1} 1 {nz} /' for j,i in perimeter)
    edit=f'''EDIT
MULTIPLY
{edge_records}
/
'''
    methane=c['fluid']=='methane'
    if methane:
        pressures=np.array([1.,5.,10.,20.,40.,60.,80.,100.,120.,140.,160.,180.,200.,240.,280.,320.,400.,600.,800.])
        bg=1.01325/pressures*(333.15/288.71) # Explicit ideal dry methane Z=1 assumption.
        pvt='DENSITY\n800 1050 0.6773 /\nPVTW\n180 1 4.5e-5 .5 0 /\nPVDG\n'+'\n'.join(f'{p:g} {b:.9g} .015' for p,b in zip(pressures,bg))+' /\n'
    else:pvt='SALINITY\n1.5 /\n'
    curves='WSF\n'+'\n'.join(f'{s:.6f} {((s-.25)/.75)**3:.8f}' for s in np.linspace(.25,1,25))+' /\nGSF\n'+'\n'.join(f'{s:.6f} {.6*(s/.75)**3:.8f} 0' for s in np.linspace(0,.75,25))+' /\n'
    depth=np.stack([top+gross*(k+.5)/nz for k in range(nz)])
    pressure=np.maximum(10,depth*.103)
    saturation=np.zeros((nz,n))
    if methane:
        site=next(s for s in g['sites'] if s['name']=='Stenlille')
        k=(site['j']-1)*nx+site['i']-1
        saturation[:2,k]=.35 # Synthetic cushion gas in a coarse top-two-layer gas bank.
    solution=keyword('PRESSURE',pressure)+keyword('SWAT',1-saturation)+keyword('SGAS',saturation)
    specs='';connections=''
    if wells:
        specs='WELSPECS\n'+'\n'.join(f"{w['name']} 'REGION' {w['i']} {w['j']} 1* {w['phase']} /" for w in wells)+'\n/\n'
        connections='COMPDAT\n'+'\n'.join(f"{w['name']} {w['i']} {w['j']} 1 {w['k2']} OPEN 2* .3 /" for w in wells)+'\n/\n'
    blocks=[]
    for half in range(120):
        injections=[];productions=[]
        for w in wells:
            name=w['name'];kind=w['kind']
            if kind=='co2_injector':
                status='OPEN' if half<40 else 'SHUT'
                injections.append(f'{name} GAS {status} RATE {c["co2_rate"]*1e9/1.868433/365:g} 1* 350 /')
            elif kind=='geothermal_injector':
                status='OPEN' if half<60 else 'SHUT'
                injections.append(f'{name} WATER {status} RATE {c["geo_rate"]*c["reinjection"]:g} 1* 350 /')
            elif kind=='geothermal_producer':
                status='OPEN' if half<60 else 'SHUT'
                productions.append(f'{name} {status} WRAT 1* {c["geo_rate"]:g} 3* 20 /')
            elif half>=40:
                injections.append(f'{name} GAS SHUT RATE 0 1* 350 /')
            elif half%2==0:
                injections.append(f'{name} GAS OPEN RATE {c["gas_rate"]:g} 1* 350 /')
            else:
                productions.append(f'{name} OPEN GRAT 2* {c["gas_rate"]:g} 2* 50 /')
        block=''
        if injections:block+='WCONINJE\n'+'\n'.join(injections)+'\n/\n'
        if productions:block+='WCONPROD\n'+'\n'.join(productions)+'\n/\n'
        blocks.append(block+'TSTEP\n182.5 /\n')
    text=f'''-- ILLUSTRATIVE REGIONAL OPERATIONS; NOT ACTUAL SITE HISTORIES
RUNSPEC
TITLE
{c['id']}
START
1 JAN 2027 /
METRIC
{'CO2STORE' if not methane else ''}
GAS
WATER
DIMENS
{nx} {ny} {nz} /
TABDIMS
1 1 40 40 /
WELLDIMS
12 30 1 12 /
UNIFOUT
GRID
INIT
{grid}
{edit}
PROPS
ROCK
180 5e-5 /
RTEMP
60 /
{pvt}
{curves}
SOLUTION
{solution}
RPTRST
BASIC=2 /
SUMMARY
FPR
FGIT
FGPT
FWIT
FWPT
FGIP
FWIP
WBHP
/
WGIT
/
WGPT
/
WWIT
/
WWPT
/
SCHEDULE
{specs}{connections}
{''.join(blocks)}
END
'''
    return text,wells


def prepare(root):
    if root.exists():raise FileExistsError('Use a fresh regional experiment root')
    g=json.loads(GRID.read_text());root.mkdir(parents=True)
    cases=[]
    for c in CONFIGS:
        text,wells=build(c,g);folder=root/c['id'];folder.mkdir()
        deck=folder/(c['id']+'.DATA');deck.write_text(text)
        cases.append(dict(**c,wells=wells,deck_sha256=hashlib.sha256(deck.read_bytes()).hexdigest()))
    (root/'manifest.json').write_text(json.dumps(dict(cases=cases,grid_sha256=hashlib.sha256(GRID.read_bytes()).hexdigest(),report_interval_days=182.5,report_steps=120,illustrative=True),indent=2))
    print('Prepared',len(cases),'illustrative cases')


def revise_support(root):
    """Retain archived rectangular-edge runs; replace only the two support cases."""
    manifest=json.loads((root/'manifest.json').read_text());g=json.loads(GRID.read_text())
    manifest['cases']=[c for c in manifest['cases'] if c['id'] not in ('CO2_CONTROL_EDGE','CO2_GEO_EDGE')]
    for c in CONFIGS:
        if 'PERIM' not in c['id']:continue
        if any(item['id']==c['id'] for item in manifest['cases']):continue
        text,wells=build(c,g);folder=root/c['id'];folder.mkdir()
        path=folder/(c['id']+'.DATA');path.write_text(text)
        manifest['cases'].append(dict(**c,wells=wells,deck_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    manifest['support_revision']='Extra storage applied once to each active cell adjoining an inactive cell or outside the grid; superseded rectangular-edge outputs retained locally but excluded.'
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2))


def run(root,workers,limit):
    manifest=json.loads((root/'manifest.json').read_text())
    if manifest['grid_sha256']!=hashlib.sha256(GRID.read_bytes()).hexdigest():raise ValueError('Grid changed')
    cases=manifest['cases'][:limit] if limit else manifest['cases']
    def execute(c):
        folder=root/c['id'];marker=folder/'success.json';deck=folder/(c['id']+'.DATA')
        digest=hashlib.sha256(deck.read_bytes()).hexdigest()
        if digest!=c['deck_sha256']:raise ValueError('Deck changed')
        if marker.exists() and json.loads(marker.read_text())['deck_sha256']==digest:return True
        output=folder/'output';output.mkdir(exist_ok=True)
        with (folder/'flow.log').open('w') as log:
            result=subprocess.run(['flow',str(deck.resolve()),'--output-dir='+str(output.resolve())],stdout=log,stderr=subprocess.STDOUT)
        ok=result.returncode==0 and (output/(c['id']+'.UNRST')).exists()
        (folder/('success.json' if ok else 'failure.json')).write_text(json.dumps(dict(returncode=result.returncode,deck_sha256=digest)))
        print(c['id'],'OK' if ok else 'FAILED',flush=True)
        return ok
    with ThreadPoolExecutor(max_workers=workers) as pool:passed=list(pool.map(execute,cases))
    if not all(passed):raise SystemExit('Regional case failure: inspect flow.log')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','run','revise-support']);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--workers',type=int,default=2);p.add_argument('--limit',type=int)
    a=p.parse_args()
    if a.action=='prepare':prepare(a.root)
    elif a.action=='revise-support':revise_support(a.root)
    else:run(a.root,a.workers,a.limit)
