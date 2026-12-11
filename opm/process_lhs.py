"""Export cell-wise pressure-change quantiles from completed LHS runs (WSL)."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from opm.io.ecl import ERst


def process(root, output):
    manifest = json.loads((root / 'manifest.json').read_text())
    geo = json.loads((Path(__file__).parent / 'data/gassum-geological-grid.json').read_text())
    nz, ny, nx = geo['nz'], geo['ny'], geo['nx']
    active = np.tile(np.asarray(geo['active'], dtype=bool), nz)
    years = list(range(1, manifest['configuration']['years'] + 1))
    runs = []
    for case in manifest['cases']:
        name = case['run_id']
        folder = root / name
        marker = json.loads((folder / 'success.json').read_text())
        digest = hashlib.sha256((folder / f'{name}.DATA').read_bytes()).hexdigest()
        if marker['returncode'] != 0 or marker['deck_sha256'] != digest:
            raise ValueError(f'{name}: failed run or changed deck')
        restart = ERst(str(folder / 'output' / f'{name}.UNRST'))
        def expand(values):
            values = np.asarray(values, dtype=float)
            if not np.isfinite(values).all():
                raise ValueError(f'{name}: nonfinite pressure')
            if values.size == active.size:
                return values.reshape(nz, ny, nx)
            if values.size != active.sum():
                raise ValueError(f'{name}: inconsistent active-cell count')
            result = np.zeros(active.size)
            result[active] = values
            return result.reshape(nz, ny, nx)
        initial = expand(restart['PRESSURE', 0])
        runs.append(np.stack([(expand(restart['PRESSURE', year]) - initial).mean(axis=0) for year in years]))
    samples = np.stack(runs)
    quantiles = np.quantile(samples, [.1, .5, .9], axis=0).transpose(1, 2, 3, 0)
    model = json.loads((output.parent / 'pressure-model.json').read_text())
    base = next(r for r in model['reservoirs'] if r['id'] == 'gassum')
    points = []
    for p in base['points']:
        point = {k: v for k, v in p.items() if not (k.startswith('scenario_') or k in ('pressure_bar', 'co2_saturation'))}
        i, j = p['grid_i'], p['grid_j']
        point['pressure_bar'] = quantiles[:, j, i].round(5).tolist()
        points.append(point)
    result = dict(id='gassum_lhs', name='Gassum · LHS 60 runs', assessment_type='deep_geothermal',
                  reference_injector=base['reference_injector'], points=points,
                  is_opm_result=True, is_lhs=True, ensemble_size=len(runs), times_years=years,
                  configuration=manifest['configuration'],
                  methodology='Arithmetic mean of six layer pressure changes, each relative to its own run initial state; cell-wise ascending 10th/50th/90th percentiles across all runs. Linear quantile interpolation. Units: bar.',
                  limitations='Illustrative screening distributions; mixed fault states and aquifer support; no calibrated mass-balance assessment. Geological fields show the reference grid.')
    output.write_text(json.dumps(result, separators=(',', ':'), allow_nan=False))
    print(json.dumps({'runs': len(runs), 'years': len(years), 'points': len(points),
                      'max_pressure_change_bar': float(samples.max()), 'output': str(output)}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('opm/lhs-runs-20261109'))
    parser.add_argument('--output', type=Path, default=Path('dist/data/lhs-pressure.json'))
    args = parser.parse_args()
    process(args.root, args.output)
