"""Build a supported Area C pressure domain and illustrative site placements.

Run with NumPy, SciPy and pyproj. Raw horizons remain untouched.
"""
import json
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree

from build_regional_area_c import HORIZON_ROOT, read_scattered, aligned_horizon_samples, read_well_locations

OUTPUT = Path('opm/data/regional-operations-grid.json')


def main():
    old = json.loads(Path('opm/data/regional-area-c-geological-grid.json').read_text())
    fj, _ = read_scattered(HORIZON_ROOT/'Top Fjerritslev Formation')
    ga, _ = read_scattered(HORIZON_ROOT/'Gassum Formation')
    vi, _ = read_scattered(HORIZON_ROOT/'Vinding Formation')
    xy, fz, gz, vz = aligned_horizon_samples(fj, ga, vi)
    valid = (-vz <= 6000) & (-gz >= 100) & (gz-vz >= 20)
    xy, fz, gz, vz = xy[valid], fz[valid], gz[valid], vz[valid]
    raw = np.vstack((fj[:,:2],ga[:,:2],vi[:,:2]))
    xmin,ymin = np.floor(raw.min(axis=0)/5000)*5000
    xmax,ymax = np.ceil(raw.max(axis=0)/5000)*5000
    nx,ny = int((xmax-xmin)/5000),int((ymax-ymin)/5000)
    targets = np.array([(xmin+(i+.5)*5000,ymin+(j+.5)*5000) for j in range(ny) for i in range(nx)])
    distance,index = cKDTree(xy).query(targets)
    top,base,seal = -gz[index],-vz[index],-fz[index]
    active = distance <= 3500
    # Use the same explicit 3-parameter datum transform recorded in Petrel's companion XML.
    ed50 = '+proj=utm +zone=32 +ellps=intl +towgs84=-87,-96,-120 +units=m +no_defs +type=crs'
    to_geo = Transformer.from_crs(ed50,'EPSG:4326',always_xy=True)
    to_grid = Transformer.from_crs('EPSG:4326',ed50,always_xy=True)
    lon,lat = to_geo.transform(targets[:,0],targets[:,1])
    wells = read_well_locations()
    records=[]
    for site in old['sites']:
        s=dict(site)
        if 'latitude' in s:s['x_m'],s['y_m']=to_grid.transform(s['longitude'],s['latitude'])
        records.append(s)
    if not any(s['name']=='Rødby' for s in records):
        matches=[name for name in wells if name.startswith('R') and name.endswith('dby-1')]
        if len(matches)!=1:raise ValueError('Ambiguous Rødby-1 well name')
        x,y=wells[matches[0]]
        records.append(dict(name='Rødby',kind='CO2 storage structure',x_m=x,y_m=y,coordinate_source='well tops: Rødby-1 (source name contains replacement character)'))
    for s in records:
        i=int(np.clip((s['x_m']-xmin)//5000,0,nx-1));j=int(np.clip((s['y_m']-ymin)//5000,0,ny-1));k=j*nx+i
        inside=xmin<=s['x_m']<xmax and ymin<=s['y_m']<ymax
        s.update(i=i+1,j=j+1,in_model_extent=bool(inside),active_cell=bool(inside and active[k]),
                 co2_eligible=bool(inside and active[k] and top[k]>=800 and top[k]-seal[k]>=20),
                 source_distance_m=round(float(distance[k]),1))
        s['lon'],s['lat']=to_geo.transform(s['x_m'],s['y_m'])
    calibration=json.loads(Path('opm/data/gassum-petrophysics-calibration.json').read_text())
    trend=calibration['porosity_depth_trend'];perm=calibration['porosity_permeability_transform']
    phi=np.clip(trend['intercept']+trend['slope_per_m']*(top+base)/2,.12,.30)
    permeability=np.clip(10**(perm['intercept']+perm['slope_times_phi']*phi),10,2000)
    result=dict(nx=nx,ny=ny,nz=6,dx_m=5000,dy_m=5000,crs=ed50,
                x_m=targets[:,0].tolist(),y_m=targets[:,1].tolist(),longitude=np.round(lon,6).tolist(),latitude=np.round(lat,6).tolist(),
                top_depth_m=top.round(2).tolist(),gross_thickness_m=(base-top).round(2).tolist(),
                porosity=phi.round(5).tolist(),permeability_md=permeability.round(3).tolist(),ntg=[.45]*len(targets),
                active=active.astype(int).tolist(),sites=records,
                support_rule='Ordered horizon triplets; top>=100 m, base<=6000 m, gross>=20 m; nearest valid source <=3500 m. CO2 injection also requires top>=800 m and seal interval>=20 m.',
                limitations=['No interpolation across unsupported areas; unsupported/out-of-domain sites retained only as markers.',
                             'Six km depth limit and 3.5 km source support are explicit screening assumptions.',
                             'No regional fault transmissibility model; no thermal transport; screening property extrapolation.'])
    OUTPUT.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Grid:',nx,ny,6,'active columns:',int(active.sum()))
    for s in records:print(s['name'],'supported:',s['active_cell'],'CO2 eligible:',s['co2_eligible'])


if __name__=='__main__':main()
