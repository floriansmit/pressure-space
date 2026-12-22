"""Cache 1/2/3 Mt/year x 20/25/30/35/40-year Alpha schedules, geothermal on/off."""
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
from pathlib import Path
import time

from operating_scenarios import run,configuration,key,DATA


def main():
    model=json.loads((DATA/'pressure-model.json').read_text())
    grid_hash=hashlib.sha256(Path('opm/data/gassum-geological-grid.json').read_bytes()).hexdigest()
    configs=[configuration(rate,years,True,geo,'00') for geo in (False,True) for years in (20,25,30,35,40) for rate in (2,3)]
    configs += [configuration(1,years,True,geo,'00') for geo in (False,True) for years in (25,30,35,40)]
    started=time.time();done=[]
    def execute(c):
        path=DATA/'operations'/(key(c)+'.json')
        if path.exists():
            data=json.loads(path.read_text())
            if data.get('version')==model['model_version'] and data.get('grid_sha256')==grid_hash and data.get('configuration')==c:return key(c)
        run(c,12)
        return key(c)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures={pool.submit(execute,c):c for c in configs}
        for future in as_completed(futures):
            done.append(future.result());print(f'CATALOG {len(done)}/{len(configs)} ready: {done[-1]}',flush=True)
    catalog=dict(rates_mt_year=[1,2,3],injection_years=[20,25,30,35,40],geothermal=[False,True],mode='00',configuration_keys=sorted(done),elapsed_seconds=round(time.time()-started),
                 existing_default_configurations=['a1-r1p0-d20-b00-g0','a1-r1p0-d20-b00-g1 (published baseline)'])
    (DATA/'operations'/'catalog.json').write_text(json.dumps(catalog,indent=2))
    print('CATALOG COMPLETE',len(done),'new configurations',catalog['elapsed_seconds'],'seconds',flush=True)


if __name__=='__main__':main()
