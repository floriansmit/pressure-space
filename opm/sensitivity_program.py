"""Prepare and execute expanded LHS and paired single-parameter experiments."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import os

import numpy as np
from build_deck import build_deck
from lhs_experiment import DEFAULT_CONFIG, lhs

ROOT = Path('opm/lhs-project-connectivity-v4')
# Illustrative ranges, not fitted probability distributions.
RANGES = {
    **{k: (v['min'], (v['min'] * v['max']) ** .5 if v['scale'] == 'log' else (v['min'] + v['max']) / 2, v['max'])
       for k, v in DEFAULT_CONFIG['parameters'].items()},
    'salinity_mol_kg': (0.1, 1.5, 3.0),
    'temperature_c': (40., 60., 80.),
    'irreducible_water': (.15, .25, .35),
    'gas_endpoint': (.3, .6, .9),
    'water_exponent': (2., 3., 4.),
    'gas_exponent': (2., 3., 4.),
    'capillary_pressure_bar': (0., .25, 1.),
    'rate_mt_yr': (.5, 1., 2.),
    'injection_years': (10, 20, 30),
    'beta_rate_mt_yr': (0., 0., 1.),
    'zeta_rate_mt_yr': (0., 0., 1.),
}
BASE = {key: values[1] for key, values in RANGES.items()}
BASE.update(fault_state='semi-open')


def deck(name, parameters):
    p = parameters
    accepted = set(DEFAULT_CONFIG['parameters']) | {'fault_state', 'beta_rate_mt_yr', 'zeta_rate_mt_yr'}
    text = build_deck(name, p['rate_mt_yr'], 60, injection_years=int(p['injection_years']),
                      include_aarhus_geothermal=True,
                      include_thorning_co2=True,
                      include_voldum_co2=True,
                      thorning_rate_mt_yr=1.0,
                      **{k: p[k] for k in accepted})
    # Use native gas/water CO2STORE inputs, omitting ignored compositional records.
    for keyword in ('COMPS', 'NCOMPS', 'CNAMES', 'ZMFVD'):
        text = re.sub(r'(?m)^' + keyword + r'\n.*?/', '', text, flags=re.S)
    for keyword in ('WELLSTRE', 'WINJGAS'):
        text = re.sub(r'(?m)^' + keyword + r'\n.*?\n/\n', '', text, flags=re.S)
    text = text.replace('GASWAT', 'GAS\nWATER').replace("'SGAS'", "'SGAS=1'")
    text = re.sub(r'RTEMP\n[^/]+/', f"RTEMP\n{p['temperature_c']} /\nSALINITY\n{p['salinity_mol_kg']} /", text)
    # Corey drainage family, no residual-gas trapping/hysteresis implied.
    swir = p['irreducible_water']
    water = '\n'.join(f'{s:.6f} {((s-swir)/(1-swir))**p["water_exponent"]:.8f}'
                      for s in np.linspace(swir, 1, 25))
    gas = '\n'.join(f'{s:.6f} {p["gas_endpoint"]*(s/(1-swir))**p["gas_exponent"]:.8f} '
                    f'{p["capillary_pressure_bar"]*(s/(1-swir))**2:.8f}'
                    for s in np.linspace(0, 1-swir, 25))
    text = re.sub(r'WSF\n.*?\nSOLUTION', f'WSF\n{water} /\nGSF\n{gas} /\n\nSOLUTION', text, flags=re.S)
    # Boundary cells get one multiplier, including corners (avoid squaring it).
    g = json.loads((Path(__file__).parent/'data/gassum-geological-grid.json').read_text())
    nx,ny,nz=g['nx'],g['ny'],g['nz']
    multiplier=p['boundary_pore_volume_multiplier']
    text=re.sub(r'(?m)^PORV .* /\n', '', text)
    bounds=f'PORV {multiplier:g} 1 1 1 {ny} 1 {nz} /\nPORV {multiplier:g} {nx} {nx} 1 {ny} 1 {nz} /\nPORV {multiplier:g} 2 {nx-1} 1 1 1 {nz} /\nPORV {multiplier:g} 2 {nx-1} {ny} {ny} 1 {nz} /'
    text=text.replace('MULTIPLY\n', 'MULTIPLY\n'+bounds+'\n')
    if p.get('dissolution_enabled',False):text=text.replace('CO2STORE\n','CO2STORE\nDISGASW\n')
    return text


def add_dissolution(root):
    manifest=json.loads((root/'manifest.json').read_text())
    if any(c['run_id']=='DISSOLUTION_ON' for c in manifest['cases']):return
    p=dict(BASE);p['dissolution_enabled']=True
    case=dict(run_id='DISSOLUTION_ON',group='paired',parameter='dissolution_enabled',level='on',parameters=p)
    folder=root/case['run_id'];folder.mkdir()
    path=folder/(case['run_id']+'.DATA');path.write_text(deck(case['run_id'],p))
    case['deck_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    manifest['cases'].append(case)
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2))


def prepare(root):
    if root.exists():
        raise FileExistsError(f'Use a fresh experiment directory: {root}')
    config=copy.deepcopy(DEFAULT_CONFIG)
    for key,(low,_,high) in RANGES.items():
        if key not in config['parameters'] and key not in ('injection_years','beta_rate_mt_yr','zeta_rate_mt_yr','rate_mt_yr'):
            config['parameters'][key]={'min':low,'max':high,'scale':'linear'}
    # lhs() validates the original parameter set: stratify added dimensions independently.
    import random
    rng=random.Random(20261110)
    cases=[]
    for sample in lhs(DEFAULT_CONFIG):
        p=dict(BASE);p.update({k:v for k,v in sample.items() if k!='run_id'})
        cases.append(dict(run_id=sample['run_id'], group='expanded_lhs', parameter=None, level=None, parameters=p))
    for key in config['parameters']:
        if key in DEFAULT_CONFIG['parameters']: continue
        slots=list(range(60));rng.shuffle(slots)
        low,_,high=RANGES[key]
        for case,slot in zip(cases,slots): case['parameters'][key]=low+(high-low)*(slot+rng.random())/60
    cases.append(dict(run_id='REFERENCE',group='paired',parameter='reference',level='reference',parameters=dict(BASE)))
    for key,(low,_,high) in RANGES.items():
        for level,value in [('low',low),('high',high)]:
            if value==BASE[key]: continue
            p=dict(BASE);p[key]=value
            cases.append(dict(run_id=f'PAIR_{len(cases):03}',group='paired',parameter=key,level=level,parameters=p))
    for level in ('open','closed'):
        p=dict(BASE);p['fault_state']=level
        cases.append(dict(run_id=f'FAULT_{level.upper()}',group='paired',parameter='fault_state',level=level,parameters=p))
    root.mkdir(parents=True)
    for case in cases:
        folder=root/case['run_id'];folder.mkdir()
        path=folder/(case['run_id']+'.DATA');path.write_text(deck(case['run_id'],case['parameters']))
        case['deck_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    (root/'manifest.json').write_text(json.dumps(dict(cases=cases,ranges=RANGES,reference=BASE,seeds={'original_dimensions':20261109,'added_dimensions':20261110},years=60),indent=2))
    print(f'Prepared {len(cases)} cases',flush=True)


def run(root, workers, limit):
    cases=json.loads((root/'manifest.json').read_text())['cases']
    if limit: cases=cases[:limit]
    def execute(case):
        folder=root/case['run_id'];path=folder/(case['run_id']+'.DATA')
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if digest!=case['deck_sha256']: raise ValueError('Deck changed')
        marker=folder/'success.json'
        if marker.exists() and json.loads(marker.read_text())['deck_sha256']==digest: return True
        output=folder/'output';output.mkdir(exist_ok=True)
        with (folder/'flow.log').open('w') as log:
            if os.name == 'nt':
                wsl_path = lambda value: '/mnt/' + str(value.resolve().drive)[0].lower() + str(value.resolve())[2:].replace('\\', '/')
                command = ['wsl.exe','-d','Ubuntu-24.04','--','flow',wsl_path(path),f'--output-dir={wsl_path(output)}']
            else:
                command = ['flow',str(path.resolve()),f'--output-dir={output.resolve()}']
            result=subprocess.run(command+['--threads-per-process=1'],stdout=log,stderr=subprocess.STDOUT)
        ok=result.returncode==0 and (output/(case['run_id']+'.UNRST')).exists()
        (folder/('success.json' if ok else 'failure.json')).write_text(json.dumps(dict(returncode=result.returncode,deck_sha256=digest)))
        print(case['run_id'], 'OK' if ok else 'FAILED',flush=True)
        return ok
    with ThreadPoolExecutor(max_workers=workers) as pool: results=list(pool.map(execute,cases))
    if not all(results): raise SystemExit('One or more simulations failed')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','run','add-dissolution']);p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--workers',type=int,default=2);p.add_argument('--limit',type=int)
    a=p.parse_args()
    if a.action=='prepare':prepare(a.root)
    elif a.action=='add-dissolution':add_dissolution(a.root)
    else:run(a.root,a.workers,a.limit)
