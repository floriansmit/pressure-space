"""Build the Aarhus--Thorning buffer at the dashboard's original 2 km resolution."""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OPM = ROOT / "opm"
MODEL = ROOT / "dist" / "data" / "pressure-model.json"
GASSUM_OUT = OPM / "data" / "gassum-geological-grid.json"
EXTENT_OUT = OPM / "data" / "buffer-extent.json"
CROP_BBOX = (9.15, 10.61, 56.03, 56.87)
GRID_SPACING_M = 2_000.0
sys.path.insert(0, str(OPM))
import build_regional_area_c as area_c
from build_regional_area_c import (CALIBRATION, aligned_horizon_samples, find_horizon,
                                   nearest_from_samples, read_scattered, wgs84_to_utm32)

area_c.HORIZON_ROOT = ROOT / "2026 Model Decode Area" / "Depth horizons EarthVision" / "Area C iter-2"

def nearest(points, lon, lat):
    return min(points, key=lambda p: (p["lon"] - lon) ** 2 + (p["lat"] - lat) ** 2)

def target_grid():
    lo_lon, hi_lon, lo_lat, hi_lat = CROP_BBOX
    corners = [wgs84_to_utm32(lat, lon) for lon, lat in ((lo_lon, lo_lat), (hi_lon, hi_lat))]
    min_x = math.floor(min(x for x, _ in corners) / GRID_SPACING_M) * GRID_SPACING_M
    max_x = math.ceil(max(x for x, _ in corners) / GRID_SPACING_M) * GRID_SPACING_M
    min_y = math.floor(min(y for _, y in corners) / GRID_SPACING_M) * GRID_SPACING_M
    max_y = math.ceil(max(y for _, y in corners) / GRID_SPACING_M) * GRID_SPACING_M
    nx, ny = int(round((max_x-min_x)/GRID_SPACING_M)), int(round((max_y-min_y)/GRID_SPACING_M))
    targets = np.asarray([(min_x+(i+.5)*GRID_SPACING_M, min_y+(j+.5)*GRID_SPACING_M)
                          for j in range(ny) for i in range(nx)], dtype=float)
    return nx, ny, targets

def main():
    fj = read_scattered(find_horizon("Top Fjerritslev Formation (Depth 1)", "Fjerritslev Formation", "Top Fjerritslev Formation", "Top Fjerritslev"))[0]
    ga = read_scattered(find_horizon("Gassum Formation (Depth 1)", "Gassum Formation", "Top Gassum Formation", "Top Gassum"))[0]
    vi = read_scattered(find_horizon("Vinding Formation (Depth 1)", "Vinding Formation", "Top Vinding Formation", "Top Vinding"))[0]
    ka = read_scattered(find_horizon("Karlebo (TS-15) (Depth 1)", "Karlebo"))[0]
    def four_horizon_samples():
        def keyed(rows): return {(int(row[3]), int(row[4])): row for row in rows}
        f, k, g, v = map(keyed, (fj, ka, ga, vi)); records=[]
        for key in sorted(set(f)&set(k)&set(g)&set(v)):
            rows=[f[key], k[key], g[key], v[key]]
            z=[row[2] for row in rows]
            if all(10 < abs(value) < 10000 for value in z) and z[0] > z[1] > z[2] > z[3]:
                records.append((rows[0][0], rows[0][1], *z))
        values=np.asarray(records,dtype=float)
        return values[:,:2], values[:,2], values[:,3], values[:,4], values[:,5]
    source_xy, fj_z, ka_z, ga_z, vi_z = four_horizon_samples()
    nx, ny, targets = target_grid()
    fj_depth = -nearest_from_samples(source_xy, fj_z, targets)
    top_depth = -nearest_from_samples(source_xy, ga_z, targets)
    base_depth = -nearest_from_samples(source_xy, vi_z, targets)
    gross, caprock = base_depth-top_depth, top_depth-fj_depth
    karlebo_top = -nearest_from_samples(source_xy, ka_z, targets)
    karlebo_gross, karlebo_caprock = top_depth-karlebo_top, karlebo_top-fj_depth
    with CALIBRATION.open(encoding="utf-8") as handle: calibration = json.load(handle)
    ph = calibration["porosity_depth_trend"]; pm = calibration["porosity_permeability_transform"]
    mid = top_depth + gross*.5
    porosity = np.clip(ph["intercept"] + ph["slope_per_m"]*mid, .12, .30)
    permeability = np.clip(10 ** (pm["intercept"] + pm["slope_times_phi"]*porosity), 10, 2000)
    valid = (np.isfinite(top_depth) & np.isfinite(base_depth) & np.isfinite(gross) &
             (base_depth > top_depth) & (gross >= 20) & (caprock >= 20) & (top_depth >= 800))
    kar_valid = (np.isfinite(karlebo_top) & (karlebo_gross >= 20) & (karlebo_caprock >= 20) &
                 (top_depth > karlebo_top) & (karlebo_top >= 800))
    from pyproj import Transformer
    to_wgs84 = Transformer.from_crs("EPSG:23032", "EPSG:4326", always_xy=True)
    longitude, latitude = zip(*(to_wgs84.transform(float(x), float(y)) for x, y in targets))
    longitude, latitude = list(longitude), list(latitude)

    regional = json.loads((OPM/"data"/"regional-operations-grid.json").read_text(encoding="utf-8"))
    site_overrides = {"Gassum": (10.02368, 56.55924), "Thorning": (9.43471, 56.27519), "Aarhus geothermal": (10.18600, 56.20300)}
    sites = []
    for original in regional["sites"]:
        site = dict(original); lon = site.get("lon", site.get("longitude")); lat = site.get("lat", site.get("latitude"))
        if site["name"] in site_overrides:
            lon, lat = site_overrides[site["name"]]; site["lon"], site["lat"] = lon, lat
        site["in_model_extent"] = site["active_cell"] = site["co2_eligible"] = False
        if lon is not None and lat is not None:
            sx, sy = wgs84_to_utm32(float(lat), float(lon)); index = int(np.argmin((targets[:,0]-sx)**2+(targets[:,1]-sy)**2))
            site["i"], site["j"] = index % nx + 1, index // nx + 1
            site["in_model_extent"] = CROP_BBOX[0] <= lon <= CROP_BBOX[1] and CROP_BBOX[2] <= lat <= CROP_BBOX[3]
            site["active_cell"] = bool(site["in_model_extent"] and valid[index]); site["co2_eligible"] = bool(site["active_cell"] and top_depth[index] >= 800)
        sites.append(site)
    sites.append({"name":"Voldum", "kind":"CO2 injection screening site", "lon":10.27849, "lat":56.35922, "coordinate_source":"Voldum-1 reference well; downflank screening offset", "placement_basis":"south-east downflank screening placement for plume migration and capillary trapping"})
    voldum = sites[-1]; sx, sy = wgs84_to_utm32(voldum["lat"], voldum["lon"]); vi = int(np.argmin((targets[:,0]-sx)**2+(targets[:,1]-sy)**2)); voldum["i"], voldum["j"] = vi % nx + 1, vi // nx + 1; voldum["in_model_extent"] = True; voldum["active_cell"] = bool(valid[vi]); voldum["co2_eligible"] = bool(valid[vi] and top_depth[vi] >= 800)
    site_map = {s["name"]: s for s in sites}; thorning = site_map["Thorning"]
    ti = (thorning["j"]-1)*nx + thorning["i"]-1; valid[ti] = True; thorning["active_cell"] = thorning["co2_eligible"] = True
    active = valid.astype(int).tolist(); mid = top_depth + gross*.5; tsd = np.maximum(np.maximum(gross,0)*.15,10)
    g = {"schema_version":"1.2.0", "source":{"geometry":"Area C iter-2 EarthVision Fjerritslev/Karlebo/Gassum/Vinding horizons resampled at 2 km", "properties":"Area C resampled screening properties calibrated from Gassum wells", "crs":"EPSG:23032", "vertical_reference":"MSL", "buffer_sites":["Aarhus geothermal Skejby","Gassum CO2","Thorning CO2","Voldum CO2"]}, "nx":nx,"ny":ny,"nz":6,"dx_m":GRID_SPACING_M,"dy_m":GRID_SPACING_M,"longitude":longitude,"latitude":latitude,"x_m":targets[:,0].tolist(),"y_m":targets[:,1].tolist(),"top_depth_m":top_depth.tolist(),"mid_reservoir_depth_m":mid.tolist(),"gross_thickness_m":np.maximum(gross,0).tolist(),"thickness_sd_m":tsd.tolist(),"porosity":porosity.tolist(),"permeability_md":permeability.tolist(),"ntg":[.72]*len(targets),"temperature_c":[50.9]*len(targets),"caprock_thickness_m":np.maximum(caprock,0).tolist(),"active":active,"sites":sites,"limitations":["2 km regional screening grid; not history-matched or permit-ready.","Cells with non-positive or sub-threshold reservoir/caprock thickness are excluded.","Gassum, Thorning and Voldum are downflank screening placements; plume migration and capillary trapping remain simplified proxies.","Karlebo uses its supplied mapped horizon; Fjerritslev is the top seal."]}
    GASSUM_OUT.write_text(json.dumps(g,separators=(",",":")),encoding="utf-8")
    model=json.loads(MODEL.read_text(encoding="utf-8")); gassum=next(r for r in model["reservoirs"] if r["id"]=="gassum"); bunter=next(r for r in model["reservoirs"] if r["id"] in ("bunter_sandstone","karlebo")); bunter["id"]="karlebo"; bunter["name"]="Karlebo Formation"; bunter["is_opm_result"]=False
    gassum["points"]=[{"lon":longitude[k],"lat":latitude[k],"depth_m":float(top_depth[k]),"thickness_m":float(max(gross[k],0)),"permeability_md":float(permeability[k]),"porosity":float(porosity[k]),"mid_reservoir_depth_m":float(mid[k]),"thickness_sd_m":float(tsd[k]),"grid_i":k%nx,"grid_j":k//nx} for k in range(len(targets)) if active[k]]
    gassum["storage_projects"] = [
        {"id":"alpha","name":"Gassum CO2","enabled":True,"rate_mt_yr":1,"lon":site_map["Gassum"]["lon"],"lat":site_map["Gassum"]["lat"],"placement_basis":"downflank of Gassum structure"},
        {"id":"beta","name":"Thorning CO2","enabled":True,"rate_mt_yr":1,"lon":site_map["Thorning"]["lon"],"lat":site_map["Thorning"]["lat"],"placement_basis":"downflank of Thorning/Bording structural high"},
        {"id":"zeta","name":"Voldum CO2","enabled":True,"rate_mt_yr":1,"lon":site_map["Voldum"]["lon"],"lat":site_map["Voldum"]["lat"],"placement_basis":"south-east downflank of Voldum structure"},
    ]
    gassum["geological_model"]={**gassum.get("geological_model",{}),"surface_cells":nx*ny,"active_surface_cells":sum(active),"geometry":g["source"]["geometry"]}
    bunter["points"]=[{"lon":longitude[k],"lat":latitude[k],"depth_m":float(karlebo_top[k]),"thickness_m":float(max(karlebo_gross[k],0)),"permeability_md":float(permeability[k]),"porosity":float(porosity[k]),"screening_proxy":False} for k in range(len(targets)) if kar_valid[k]]; bunter["grid_extent_note"]="Karlebo mapped from the supplied Area C iter-2 horizon; Fjerritslev is the top seal."
    EXTENT_OUT.write_text(json.dumps({"grid":{"nx":nx,"ny":ny,"spacing_m":GRID_SPACING_M},"sites":{name:{"lon":site_map[name].get("lon"),"lat":site_map[name].get("lat")} for name in ("Aarhus geothermal","Gassum","Thorning","Voldum")}},indent=2)+"\n",encoding="utf-8")
    MODEL.write_text(json.dumps(model,separators=(",",":")),encoding="utf-8")
    print(json.dumps({"gassum_grid":[nx,ny,6],"active_surface_cells":sum(active),"thorning_cell":[thorning["i"],thorning["j"]]},indent=2))

if __name__ == "__main__": main()
