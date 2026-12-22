"""Run exact LHS configurations for independent Alpha and geothermal controls.

Run inside Ubuntu WSL; exported JSON can also be served by static hosting.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import fcntl

import numpy as np
from opm.io.ecl import ERst, ESmry
from site_scenarios import cases, scenario, PLANTS
from operation_config import configuration, key

ROOT=Path('opm/lhs-project-operating-v6')
DATA=Path('dist/data')


def make_deck(case,config,control=False):
    original=scenario(case,config['mode'])
    head,schedule=original.split('\nSCHEDULE\n',1)
    sections=''.join(keyword+'\n'+re.search(r'(?ms)^'+keyword+r'\n(.*?)\n/\n',schedule)[1]+'\n/\n' for keyword in ('WELSPECS','COMPDAT'))
    blocks=[]
    for year in range(60):
        injections=[];productions=[]
        for well,enabled,rate,duration in [
            ('INJ1',config['alpha'],config['rate'],config['years']),
            ('THORNING',config['mode'][0]=='1',1,20),('VOLDUM',config['mode'][1]=='1',1,20)]:
            opened=enabled and year<duration and not control
            q=round(rate*1e9/1.87/365.25) if opened else 0
            injections.append(f'{well} GAS {"OPEN" if opened else "SHUT"} RATE {q} 1* 285 /')
        for plant in PLANTS:
            opened=config['geothermal'] and year<20
            status='OPEN' if opened else 'SHUT';q=2400 if opened else 0
            injections.append(f'{plant}I WATER {status} RATE {q} 1* 350 /')
            productions.append(f'{plant}P {status} WRAT 1* {q} 3* 20 /')
        blocks.append('WCONINJE\n'+'\n'.join(injections)+'\n/\nWCONPROD\n'+'\n'.join(productions)+'\n/\nTSTEP\n365 /\n')
    return head+'\nSCHEDULE\nRPTRST\nBASIC=2 /\n'+sections+''.join(blocks)+'\nEND\n'


def run(config,workers=8):
    root=ROOT/key(config);root.mkdir(parents=True,exist_ok=True)
    # A browser request and a precompute worker may request the same configuration.
    with (root/'run.lock').open('a') as mutex:
        fcntl.flock(mutex,fcntl.LOCK_EX)
        return run_locked(config,workers)


def run_locked(config,workers=8):
    name=key(config);root=ROOT/name;root.mkdir(parents=True,exist_ok=True)
    model=json.loads((DATA/'pressure-model.json').read_text());r=next(r for r in model['reservoirs'] if r['id']=='gassum')
    grid=Path('opm/data/gassum-geological-grid.json')
    grid_hash=hashlib.sha256(grid.read_bytes()).hexdigest()
    signature=hashlib.sha256((grid_hash+json.dumps(config,sort_keys=True)).encode()).hexdigest()
    # Operating parameters are controlled externally; omit their old paired experiments.
    runs=[c for c in cases() if c['parameter'] not in ('rate_mt_yr','injection_years')]
    years=r['times_years'];points=r['points'];count=len(points)
    g=json.loads(grid.read_text());active=np.tile(np.asarray(g['active'],bool),g['nz'])
    assert [p['grid_j']*g['nx']+p['grid_i'] for p in points]==list(np.flatnonzero(g['active']))
    def extract_pressure(path):
        rst=ERst(str(path))
        def pressure(step):
            values=np.array(rst['PRESSURE',step],dtype=float)
            if values.size==active.size:values=values[active]
            if values.size!=6*count or not np.isfinite(values).all():raise ValueError('Restart grid/pressure mismatch')
            return values.reshape(6,count).mean(axis=0)
        initial=pressure(0)
        return np.stack([pressure(y)-initial for y in years],axis=1)
    lock=threading.Lock();completed=0;total=len(runs)*(2 if config['geothermal'] else 1)
    controls={}
    def control_folder(case):
        if case['run_id'] not in controls:
            deck=make_deck(case,config,True);digest=hashlib.sha256(deck.encode()).hexdigest()
            controls[case['run_id']]=ROOT/'shared-controls'/grid_hash/digest
        return controls[case['run_id']]
    def update_status(state='running',error=None):
        with lock:
            payload=dict(state=state,completed=completed,total=total,configuration=config,key=name,error=error)
            temporary=root/'status.tmp';temporary.write_text(json.dumps(payload));temporary.replace(root/'status.json')
    update_status()
    def execute(case,control):
        if not control:return execute_locked(case,False)
        folder=control_folder(case);folder.mkdir(parents=True,exist_ok=True)
        # Reuse only byte-identical decks with the same grid hash, across configurations.
        with (folder/'run.lock').open('a') as mutex:
            fcntl.flock(mutex,fcntl.LOCK_EX)
            return execute_locked(case,True)
    def execute_locked(case,control):
        nonlocal completed
        folder=control_folder(case) if control else root/'operating'/case['run_id'];folder.mkdir(parents=True,exist_ok=True)
        deck=make_deck(case,config,control);digest=hashlib.sha256(deck.encode()).hexdigest()
        marker=folder/'success.json'
        if marker.exists() and json.loads(marker.read_text())==dict(deck_sha256=digest,grid_sha256=grid_hash):
            with lock:completed+=1
            update_status();return folder
        with tempfile.TemporaryDirectory(prefix='pressure-operations-') as tmp:
            path=Path(tmp)/'RUN.DATA';path.write_text(deck)
            with (folder/'flow.log').open('w') as log:
                result=subprocess.run(['flow','RUN.DATA','--threads-per-process=1'],cwd=tmp,stdout=log,stderr=subprocess.STDOUT)
            if result.returncode:raise RuntimeError('Flow failed: '+str(folder/'flow.log'))
            shutil.copyfile(folder/'flow.log',Path(tmp)/'flow.log')
            energy,audit=read_metrics(Path(tmp),control)
            (folder/'metrics.json').write_text(json.dumps(dict(deck_sha256=digest,grid_sha256=grid_hash,energy=energy,audit=audit),allow_nan=False))
            if not control:
                # Read native Linux restart output before copying it to the Windows mount.
                # The full UNRST is retained; compact pressure arrays accelerate aggregation.
                np.save(folder/'pressure.npy',extract_pressure(path.with_suffix('.UNRST')))
            for ext in (['SMSPEC','UNSMRY'] if control else ['UNRST','SMSPEC','UNSMRY']):
                shutil.copyfile(path.with_suffix('.'+ext),folder/('RUN.'+ext))
        (folder/'RUN.DATA').write_text(deck)
        marker.write_text(json.dumps(dict(deck_sha256=digest,grid_sha256=grid_hash)))
        with lock:completed+=1
        update_status();return folder
    def read_metrics(folder,control=False):
        s=ESmry(str(folder/'RUN.SMSPEC'));available=set(s.keys())
        def vector(k):
            if k not in available:raise ValueError('Missing summary '+k)
            return np.array(s[k],dtype=float)
        gas={w:float(vector('WGIT:'+w)[-1]) for w in ('INJ1','THORNING','VOLDUM')}
        enabled=[config['alpha'],config['mode'][0]=='1',config['mode'][1]=='1']
        for on,vol in zip(enabled,gas.values()):
            if (on and not control and vol<=0) or ((not on or control) and vol!=0):raise ValueError('Gas switch did not match actual injection')
        energy={};water={}
        for plant in PLANTS:
            inj=vector('WWIT:'+plant+'I');prod=vector('WWPT:'+plant+'P')
            np.testing.assert_allclose(inj,prod,atol=5)
            if config['geothermal']:np.testing.assert_allclose(inj[-1],2400*365*20,rtol=.0001)
            elif np.any(inj) or np.any(prod):raise ValueError('Off geothermal wells circulated water')
            head=vector('WBHP:'+plant+'I')-vector('WBHP:'+plant+'P')
            energy[plant]=float(np.dot(np.diff(inj,prepend=0),head)/25.2)
            water[plant]=dict(injected_sm3=float(inj[-1]),produced_sm3=float(prod[-1]))
        density=float(re.search(r'The surface density of CO2 is ([0-9.]+)',(folder/'flow.log').read_text())[1])
        return energy,dict(actual_gas_injection_sm3=gas,actual_water_volumes=water,actual_injected_co2_mt=sum(gas.values())*density/1e9)
    def metrics(folder,control=False):
        marker=json.loads((folder/'success.json').read_text());cache=folder/'metrics.json'
        if cache.exists():
            saved=json.loads(cache.read_text())
            if all(saved.get(k)==v for k,v in marker.items()):return saved['energy'],saved['audit']
        # Legacy results may have no compact metrics yet. Read copied summary files
        # natively, avoiding thousands of small reads over the Windows mount.
        with tempfile.TemporaryDirectory(prefix='pressure-summary-') as tmp:
            for name in ('RUN.SMSPEC','RUN.UNSMRY','flow.log'):shutil.copyfile(folder/name,Path(tmp)/name)
            energy,audit=read_metrics(Path(tmp),control)
        cache.write_text(json.dumps(dict(**marker,energy=energy,audit=audit),allow_nan=False))
        return energy,audit
    try:
        jobs=[(c,control) for c in runs for control in ([True,False] if config['geothermal'] else [False])]
        with ThreadPoolExecutor(max_workers=workers) as pool:list(pool.map(lambda job:execute(*job),jobs))
        samples=[];paired=[];qa=[];power={}
        for c in runs:
            folder=root/'operating'/c['run_id'];energy,audit=metrics(folder)
            baseline=metrics(control_folder(c),True)[0] if config['geothermal'] else {p:0 for p in PLANTS}
            power[c['run_id']]=dict(years=20,**{p:round(energy[p]-baseline[p],4) for p in PLANTS})
            compact=folder/'pressure.npy'
            values=np.load(compact) if compact.exists() else extract_pressure(folder/'RUN.UNRST')
            if values.shape!=(count,len(years)) or not np.isfinite(values).all():raise ValueError('Invalid compact pressure cache')
            audit.update(run_id=c['run_id'],deck_sha256=json.loads((folder/'success.json').read_text())['deck_sha256'])
            qa.append(audit)
            if c['group']=='expanded_lhs':samples.append(values)
            else:
                params=dict(c['parameters'],rate_mt_yr=config['rate'] if config['alpha'] else 0,injection_years=config['years'],beta_rate_mt_yr=int(config['mode'][0]),zeta_rate_mt_yr=int(config['mode'][1]))
                paired.append(dict(run_id=c['run_id'],parameter=c['parameter'],level=c['level'],parameters=params,pressure=values.round(5).tolist(),actual_injected_co2_mt=audit['actual_injected_co2_mt']))
        assert len(samples)==60
        result=dict(version=model['model_version'],configuration=config,key=name,mode=config['mode'],source_signature=signature,grid_sha256=grid_hash,
                    pressure=np.quantile(samples,[.1,.5,.9],axis=0).transpose(1,2,0).round(5).tolist(),paired=paired,qa=qa,power=power,
                    operation_note='Alpha has its selected schedule. Beta/Zeta and enabled geothermal plants operate for 20 years. All reported fields are direct matched OPM outputs, not scaled responses.')
        output=DATA/'operations'/f'{name}.json';output.parent.mkdir(exist_ok=True)
        tmp=output.with_suffix('.tmp');tmp.write_text(json.dumps(result,separators=(',',':'),allow_nan=False));tmp.replace(output)
        update_status('complete');print('Exported',name,len(samples),'LHS +',len(paired),'paired',flush=True)
    except Exception as error:
        update_status('failed',str(error));raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--rate',type=float,default=1);p.add_argument('--years',type=int,default=20);p.add_argument('--alpha',type=int,choices=(0,1),default=1);p.add_argument('--geothermal',type=int,choices=(0,1),default=1);p.add_argument('--mode',default='00');p.add_argument('--workers',type=int,default=8)
    a=p.parse_args();run(configuration(a.rate,a.years,bool(a.alpha),bool(a.geothermal),a.mode),a.workers)
