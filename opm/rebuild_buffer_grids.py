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
from scipy.spatial import cKDTree
from scipy.ndimage import distance_transform_edt, label
from scipy.interpolate import LinearNDInterpolator
from build_regional_area_c import (
    CALIBRATION,
    HORIZON_ROOT,
    read_scattered,
    WELL_TOPS,
    wgs84_to_utm32,
)


def surface(path):
    return {tuple(row[:2]): -row[2] for row in read_scattered(path)[0]}


def sample(targets, *paths):
    layers = [surface(path) for path in paths]
    keys = sorted(set.intersection(*(set(layer) for layer in layers)))
    distance, index = cKDTree(keys).query(targets)
    values = np.array([[layer[keys[k]] for layer in layers] for k in index])
    return distance, values.T


def target_grid():
    lo_lon, hi_lon, lo_lat, hi_lat = CROP_BBOX
    corners = [
        wgs84_to_utm32(lat, lon) for lon, lat in ((lo_lon, lo_lat), (hi_lon, hi_lat))
    ]
    min_x = math.floor(min(x for x, _ in corners) / GRID_SPACING_M) * GRID_SPACING_M
    max_x = math.ceil(max(x for x, _ in corners) / GRID_SPACING_M) * GRID_SPACING_M
    min_y = math.floor(min(y for _, y in corners) / GRID_SPACING_M) * GRID_SPACING_M
    max_y = math.ceil(max(y for _, y in corners) / GRID_SPACING_M) * GRID_SPACING_M
    nx, ny = int(round((max_x - min_x) / GRID_SPACING_M)), int(
        round((max_y - min_y) / GRID_SPACING_M)
    )
    targets = np.asarray(
        [
            (min_x + (i + 0.5) * GRID_SPACING_M, min_y + (j + 0.5) * GRID_SPACING_M)
            for j in range(ny)
            for i in range(nx)
        ],
        dtype=float,
    )
    return nx, ny, targets


def main():
    nx, ny, targets = target_grid()
    iteration = HORIZON_ROOT.parent / "Area C iter-2"
    # A missing seal or TS-15 pick must never shift the reservoir sample.
    distance, (top_depth, base_depth) = sample(
        targets,
        iteration / "Gassum Formation (Depth 1)",
        iteration / "Vinding Formation (Depth 1)",
    )
    ds, (fj_depth,) = sample(targets, iteration / "Top Fjerritslev Formation (Depth 1)")
    seal_fallback = ds > 1000
    local_distance, (local_seal,) = sample(
        targets[seal_fallback], HORIZON_ROOT / "Top Fjerritslev Formation"
    )
    if distance.max() > 2000 or local_distance.max() > 1000:
        raise ValueError("Missing local depth control")
    fj_depth[seal_fallback] = local_seal
    gross = base_depth - top_depth
    # Isolate the anomalous thick cluster immediately east of Hobro-1.
    # This mask does not cap regional mapped thicknesses.
    hobro_xy = (538946.73, 6274108.59)
    patch = (np.linalg.norm(targets - hobro_xy, axis=1) < 8000) & (gross > 250)
    support = ~patch & (gross >= 20) & (distance <= 1000)
    for field in (top_depth, gross):
        field[patch] = LinearNDInterpolator(targets[support], field[support])(
            targets[patch]
        )
    # Bridge only the inversion connected to the hypothetical Thorning injector.
    supported = (gross >= 20) & (top_depth > fj_depth)
    regions, _ = label((gross <= 0).reshape(ny, nx))
    site_overrides = {
        "Gassum": (10.02368, 56.55924),
        "Thorning": (9.43471, 56.27519),
        "Aarhus geothermal": (10.18600, 56.20300),
    }
    thorning_xy = wgs84_to_utm32(*reversed(site_overrides["Thorning"]))
    thorning_region = regions.ravel()[cKDTree(targets).query(thorning_xy)[1]]
    gap = (thorning_region != 0) & (regions.ravel() == thorning_region) & (gross <= 0)
    interpolator = LinearNDInterpolator(targets[supported], gross[supported])
    estimates = interpolator(targets[gap])
    gross[gap] = np.nan_to_num(estimates)
    gap &= gross > 0
    # Tie the reservoir interval to measured picks at well-containing cells.
    picks = {}
    for line in WELL_TOPS.read_text(errors="replace").splitlines():
        fields = line.split('"')
        if len(fields) < 4 or fields[1] not in (
            "Gassum Formation",
            "Vinding Formation",
        ):
            continue
        x, y, z = map(float, fields[0].split()[:3])
        if np.max(np.abs(targets - [x, y]), axis=1).min() <= GRID_SPACING_M / 2:
            picks.setdefault((x, y), {})[fields[1]] = -z
    for xy, horizons in picks.items():
        if len(horizons) != 2:
            continue
        radius = np.linalg.norm(targets - xy, axis=1)
        cell = radius.argmin()
        top = horizons["Gassum Formation"]
        thickness = horizons["Vinding Formation"] - top
        if not 800 <= top < 5000 or thickness < 20:
            raise ValueError(horizons)
        # Taper across the Hobro anomaly, and two cells at other wells.
        radius_m = 8000 if xy == hobro_xy else 4000
        weights = (
            np.maximum(
                0, 1 - np.linalg.norm(targets - targets[cell], axis=1) / radius_m
            )
            ** 2
        )
        top_depth += weights * (top - top_depth[cell])
        gross *= (
            np.exp(weights * np.log(thickness / gross[cell])) if gross[cell] > 0 else 1
        )
        gross[cell] = thickness
    # Restrict the alternative isochore to the connected thin interval
    # south of Randers, with a smooth 6 km transition at its perimeter.
    thin, _ = label((gross < 20).reshape(ny, nx))
    seed = cKDTree(targets).query([563000, 6247000])[1]
    region = thin.ravel()[seed]
    core = thin == region
    if not region or core.sum() != 81:
        raise ValueError("Review changed Randers footprint before applying thickness")
    radius = distance_transform_edt(~core).ravel() * GRID_SPACING_M
    u = np.clip(1 - radius / 6000, 0, 1)
    weight = u * u * (3 - 2 * u)
    local = weight > 0
    dist, (original_top, original_base) = sample(
        targets[local], HORIZON_ROOT / "Gassum Formation",
        HORIZON_ROOT / "Vinding Formation")
    original_gross = original_base - original_top
    if dist.max() > 1000 or not np.all(original_gross > 0):
        raise ValueError("Insufficient original thickness support south of Randers")
    gross[local] = (1 - weight[local]) * gross[local] + weight[local] * original_gross
    base_depth = top_depth + gross
    caprock = top_depth - fj_depth
    # Preserve the local TS-15 position within the seal-to-Gassum interval.
    kd, (seal, kar, gas) = sample(
        targets,
        iteration / "Top Fjerritslev Formation (Depth 1)",
        iteration / "Karlebo (TS-15) (Depth 1)",
        iteration / "Gassum Formation (Depth 1)",
    )
    fraction = np.divide(
        kar - seal, gas - seal, out=np.zeros_like(kar), where=gas > seal
    )
    karlebo_top = fj_depth + fraction * caprock
    karlebo_gross, karlebo_caprock = top_depth - karlebo_top, karlebo_top - fj_depth
    with CALIBRATION.open(encoding="utf-8") as handle:
        calibration = json.load(handle)
    ph = calibration["porosity_depth_trend"]
    pm = calibration["porosity_permeability_transform"]
    mid = top_depth + gross * 0.5
    porosity = np.clip(ph["intercept"] + ph["slope_per_m"] * mid, 0.12, 0.30)
    permeability = np.clip(
        10 ** (pm["intercept"] + pm["slope_times_phi"] * porosity), 10, 2000
    )
    valid = (
        np.isfinite(top_depth)
        & np.isfinite(base_depth)
        & np.isfinite(gross)
        & (base_depth > top_depth)
        & (top_depth > 0)
        & (permeability > 0)
    )
    # Containment is a static screen, independent of ACTNUM.
    seal_screen = np.select(
        [~np.isfinite(caprock) | (caprock <= 0), caprock < 20, seal_fallback],
        ["unresolved", "thin", "fallback"], default="mapped")
    eligible = valid & (gross >= 20) & (top_depth >= 800) & (seal_screen == "mapped")
    kar_valid = (
        (kd <= 1000)
        & np.isfinite(karlebo_top)
        & (karlebo_gross >= 20)
        & (karlebo_caprock >= 20)
        & (top_depth > karlebo_top)
        & (karlebo_top >= 800)
    )
    # Use the same screening trend at the proxy interval's own midpoint.
    kar_mid = (karlebo_top + top_depth) / 2
    kar_phi = np.clip(ph["intercept"] + ph["slope_per_m"] * kar_mid, 0.12, 0.30)
    kar_perm = np.clip(
        10 ** (pm["intercept"] + pm["slope_times_phi"] * kar_phi), 10, 2000
    )
    from pyproj import Transformer

    to_wgs84 = Transformer.from_crs("EPSG:23032", "EPSG:4326", always_xy=True)
    longitude, latitude = zip(
        *(to_wgs84.transform(float(x), float(y)) for x, y in targets)
    )
    longitude, latitude = list(longitude), list(latitude)

    regional = json.loads(
        (OPM / "data" / "regional-operations-grid.json").read_text(encoding="utf-8")
    )
    sites = []
    for original in regional["sites"]:
        site = dict(original)
        lon = site.get("lon", site.get("longitude"))
        lat = site.get("lat", site.get("latitude"))
        if site["name"] in site_overrides:
            lon, lat = site_overrides[site["name"]]
            site["lon"], site["lat"] = lon, lat
        site["in_model_extent"] = site["active_cell"] = site["co2_eligible"] = False
        if lon is not None and lat is not None:
            sx, sy = wgs84_to_utm32(float(lat), float(lon))
            index = int(
                np.argmin((targets[:, 0] - sx) ** 2 + (targets[:, 1] - sy) ** 2)
            )
            site["i"], site["j"] = index % nx + 1, index // nx + 1
            site["in_model_extent"] = (
                CROP_BBOX[0] <= lon <= CROP_BBOX[1]
                and CROP_BBOX[2] <= lat <= CROP_BBOX[3]
            )
            site["active_cell"] = bool(site["in_model_extent"] and valid[index])
            site["co2_eligible"] = bool(site["in_model_extent"] and eligible[index])
        sites.append(site)
    sites.append(
        {
            "name": "Voldum",
            "kind": "CO2 injection screening site",
            "lon": 10.27849,
            "lat": 56.35922,
            "coordinate_source": "Voldum-1 reference well; downflank screening offset",
            "placement_basis": "south-east downflank screening placement for plume migration and capillary trapping",
        }
    )
    voldum = sites[-1]
    sx, sy = wgs84_to_utm32(voldum["lat"], voldum["lon"])
    vi = int(np.argmin((targets[:, 0] - sx) ** 2 + (targets[:, 1] - sy) ** 2))
    voldum["i"], voldum["j"] = vi % nx + 1, vi // nx + 1
    voldum["in_model_extent"] = True
    voldum["active_cell"] = bool(valid[vi])
    voldum["co2_eligible"] = bool(eligible[vi])
    site_map = {s["name"]: s for s in sites}
    thorning = site_map["Thorning"]
    if not all(
        site_map[name]["active_cell"] for name in site_overrides.keys() | {"Voldum"}
    ):
        raise ValueError("Inactive operating site")
    if not all(site_map[name]["co2_eligible"] for name in ("Gassum", "Thorning", "Voldum")):
        raise ValueError("CO2 site fails injection screen")
    active = valid.astype(int).tolist()
    mid = top_depth + gross * 0.5
    tsd = np.maximum(np.maximum(gross, 0) * 0.15, 10)
    g = {
        "schema_version": "1.2.0",
        "source": {
            "geometry": "Area C iter-2 Gassum/Vinding, well-tied at 2 km. Original Area C gross thickness south of Randers with a 6 km smooth taper. Local Hobro correction, interpolated Thorning inversion and original Area C seal where iter-2 lacks local control.",
            "properties": "Area C resampled screening properties calibrated from Gassum wells",
            "crs": "EPSG:23032",
            "vertical_reference": "MSL",
            "buffer_sites": [
                "Aarhus geothermal Skejby",
                "Gassum CO2",
                "Thorning CO2",
                "Voldum CO2",
            ],
        },
        "nx": nx,
        "ny": ny,
        "nz": 6,
        "dx_m": GRID_SPACING_M,
        "dy_m": GRID_SPACING_M,
        "longitude": longitude,
        "latitude": latitude,
        "x_m": targets[:, 0].tolist(),
        "y_m": targets[:, 1].tolist(),
        "top_depth_m": top_depth.tolist(),
        "mid_reservoir_depth_m": mid.tolist(),
        "gross_thickness_m": np.maximum(gross, 0).tolist(),
        "thickness_sd_m": tsd.tolist(),
        "porosity": porosity.tolist(),
        "permeability_md": permeability.tolist(),
        "ntg": [0.72] * len(targets),
        "temperature_c": [50.9] * len(targets),
        "caprock_thickness_m": np.maximum(caprock, 0).tolist(),
        "active": active,
        "sites": sites,
        "limitations": [
            "2 km regional screening grid; not history-matched or permit-ready.",
            "Positive reservoir intervals transmit flow independently of the CO2 well screen. Seal separation is a proxy only.",
            "Gassum, Thorning and Voldum are downflank screening placements; plume migration and capillary trapping remain simplified proxies.",
            "Karlebo uses the relative iter-2 TS-15 position and Gassum property trends. Fjerritslev is the top seal.",
        ],
    }
    g["co2_eligible"] = eligible.tolist()
    g["seal_screen"] = seal_screen.tolist()
    g["original_thickness_weight"] = weight.tolist()
    g["hobro_correction"] = patch.tolist()
    g["seal_fallback"] = seal_fallback.tolist()
    g["interpolated_thickness"] = gap.tolist()
    for xy, horizons in picks.items():
        if len(horizons) == 2:
            cell = cKDTree(targets).query(xy)[1]
            if not valid[cell] or not np.allclose(
                [top_depth[cell], base_depth[cell]],
                [horizons["Gassum Formation"], horizons["Vinding Formation"]],
                rtol=0,
                atol=0.01,
            ):
                raise ValueError(f"Well tie failed at {xy}")
    GASSUM_OUT.write_text(json.dumps(g, separators=(",", ":")), encoding="utf-8")
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    gassum = next(r for r in model["reservoirs"] if r["id"] == "gassum")
    karlebo = next(
        r for r in model["reservoirs"] if r["id"] in ("bunter_sandstone", "karlebo")
    )
    karlebo["id"] = "karlebo"
    karlebo["name"] = "Karlebo Formation"
    karlebo["is_opm_result"] = False
    gassum["points"] = [
        {
            "lon": longitude[k],
            "lat": latitude[k],
            "depth_m": float(top_depth[k]),
            "thickness_m": float(max(gross[k], 0)),
            "permeability_md": float(permeability[k]),
            "porosity": float(porosity[k]),
            "mid_reservoir_depth_m": float(mid[k]),
            "thickness_sd_m": float(tsd[k]),
            "interpolated_thickness": bool(gap[k]),
            "hobro_correction": bool(patch[k]),
            "original_thickness_weight": float(weight[k]),
            "co2_eligible": bool(eligible[k]),
            "seal_screen": str(seal_screen[k]),
            "seal_interval_m": float(caprock[k]),
            "grid_i": k % nx,
            "grid_j": k // nx,
        }
        for k in range(len(targets))
        if active[k]
    ]
    gassum["storage_projects"] = [
        {
            "id": "alpha",
            "name": "Gassum CO2",
            "enabled": True,
            "rate_mt_yr": 1,
            "lon": site_map["Gassum"]["lon"],
            "lat": site_map["Gassum"]["lat"],
            "placement_basis": "downflank of Gassum structure",
        },
        {
            "id": "beta",
            "name": "Thorning CO2",
            "enabled": True,
            "rate_mt_yr": 1,
            "lon": site_map["Thorning"]["lon"],
            "lat": site_map["Thorning"]["lat"],
            "placement_basis": "downflank of Thorning/Bording structural high",
        },
        {
            "id": "zeta",
            "name": "Voldum CO2",
            "enabled": True,
            "rate_mt_yr": 1,
            "lon": site_map["Voldum"]["lon"],
            "lat": site_map["Voldum"]["lat"],
            "placement_basis": "south-east downflank of Voldum structure",
        },
    ]
    gassum["geological_model"] = {
        **gassum.get("geological_model", {}),
        "surface_cells": nx * ny,
        "active_surface_cells": sum(active),
        "geometry": g["source"]["geometry"],
    }
    karlebo["points"] = [
        {
            "lon": longitude[k],
            "lat": latitude[k],
            "depth_m": float(karlebo_top[k]),
            "thickness_m": float(max(karlebo_gross[k], 0)),
            "permeability_md": float(kar_perm[k]),
            "porosity": float(kar_phi[k]),
            "grid_i": k % nx,
            "grid_j": k // nx,
            "mid_reservoir_depth_m": float(kar_mid[k]),
            "screening_proxy": True,
        }
        for k in range(len(targets))
        if kar_valid[k]
    ]
    karlebo["grid_extent_note"] = (
        "Karlebo proxy based on relative iter-2 TS-15 position in the corrected interval; Fjerritslev is the top seal."
    )
    EXTENT_OUT.write_text(
        json.dumps(
            {
                "grid": {"nx": nx, "ny": ny, "spacing_m": GRID_SPACING_M},
                "sites": {
                    name: {
                        "lon": site_map[name].get("lon"),
                        "lat": site_map[name].get("lat"),
                    }
                    for name in ("Aarhus geothermal", "Gassum", "Thorning", "Voldum")
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    MODEL.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")
    print(
        json.dumps(
            {
                "gassum_grid": [nx, ny, 6],
                "active_surface_cells": sum(active),
                "thorning_cell": [thorning["i"], thorning["j"]],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
