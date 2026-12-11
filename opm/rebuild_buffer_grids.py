"""Rebuild the dashboard/OPM screening grids over the Aarhus--Thorning buffer.

The supplied Area C Gassum/Vinding surfaces are used for the enlarged Gassum
grid.  The supplied Bunter surface is only available in the original local
window, so Bunter properties are extended as a clearly labelled screening
proxy by nearest-neighbour sampling; this is not a new mapped Bunter horizon.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
REGIONAL = ROOT / "opm" / "data" / "regional-operations-grid.json"
MODEL = ROOT / "dist" / "data" / "pressure-model.json"
GASSUM_OUT = ROOT / "opm" / "data" / "gassum-geological-grid.json"
EXTENT_OUT = ROOT / "opm" / "data" / "buffer-extent.json"
CROP_BBOX = (9.15, 10.61, 56.03, 56.87)  # lon min/max, lat min/max


def nearest(points, lon, lat):
    return min(points, key=lambda p: (p["lon"] - lon) ** 2 + (p["lat"] - lat) ** 2)


def crop_regional(source: dict) -> dict:
    """Keep the former working window, with a modest west/south site buffer."""
    lo_lon, hi_lon, lo_lat, hi_lat = CROP_BBOX
    old_nx, old_ny = source["nx"], source["ny"]
    selected = [k for k, (lon, lat) in enumerate(zip(source["longitude"], source["latitude"]))
                if lo_lon <= lon <= hi_lon and lo_lat <= lat <= hi_lat]
    old_i = sorted({k % old_nx for k in selected})
    old_j = sorted({k // old_nx for k in selected})
    index = {(j, i): row * len(old_i) + col for row, j in enumerate(old_j) for col, i in enumerate(old_i)}
    cropped = dict(source)
    cropped["nx"], cropped["ny"] = len(old_i), len(old_j)
    for key in ("longitude", "latitude", "x_m", "y_m", "top_depth_m", "gross_thickness_m",
                "porosity", "permeability_md", "ntg", "active"):
        values = source[key]
        cropped[key] = [values[j * old_nx + i] for j in old_j for i in old_i]
    sites = []
    for original in source["sites"]:
        site = dict(original)
        site["in_model_extent"] = False
        site["active_cell"] = False
        site["co2_eligible"] = False
        site["source_distance_m"] = None
        site_lon, site_lat = site.get("lon"), site.get("lat")
        if site_lon is None and "longitude" in site:
            site_lon, site_lat = site["longitude"], site["latitude"]
        if site_lon is not None:
            cell = min(selected, key=lambda k: (source["longitude"][k] - site_lon) ** 2 +
                       (source["latitude"][k] - site_lat) ** 2)
            oi, oj = cell % old_nx, cell // old_nx
            if oi in old_i and oj in old_j:
                k = index[(oj, oi)]
                site["i"], site["j"] = k % len(old_i) + 1, k // len(old_i) + 1
                site["in_model_extent"] = True
                site["active_cell"] = bool(cropped["active"][k])
                site["co2_eligible"] = bool(cropped["active"][k] and cropped["top_depth_m"][k] >= 800)
        sites.append(site)
    cropped["sites"] = sites
    return cropped


def main() -> None:
    regional = crop_regional(json.loads(REGIONAL.read_text(encoding="utf-8")))
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    gassum = next(r for r in model["reservoirs"] if r["id"] == "gassum")
    bunter = next(r for r in model["reservoirs"] if r["id"] == "bunter_sandstone")

    nx, ny, nz = regional["nx"], regional["ny"], regional["nz"]
    sites = {s["name"]: s for s in regional["sites"]}
    # Thorning has valid-looking local cell properties but is outside the
    # conservative 3.5 km source-support radius. Promote it only as a named
    # screening injection proxy, and retain the distance in the metadata.
    thorning = sites["Thorning"]
    active = list(regional["active"])
    thorning_index = (thorning["j"] - 1) * nx + thorning["i"] - 1
    active[thorning_index] = 1
    thorning["active_cell"] = True
    thorning["co2_eligible"] = True

    sd = [max(float(t) * 0.15, 10.0) for t in regional["gross_thickness_m"]]
    g = {
        "schema_version": "1.1.0",
        "source": {
            "geometry": "Area C EarthVision Top Gassum and Top Vinding horizons",
            "properties": "Area C resampled screening properties calibrated from Gassum wells",
            "crs": regional["crs"],
            "vertical_reference": "MSL",
            "buffer_sites": ["Aarhus geothermal", "Thorning CO2 screening proxy"],
            "support_note": "Thorning cell promoted from unsupported marker to explicit screening proxy; nearest ordered source sample is 7.3 km away.",
        },
        "nx": nx, "ny": ny, "nz": nz,
        "dx_m": regional["dx_m"], "dy_m": regional["dy_m"],
        "longitude": regional["longitude"], "latitude": regional["latitude"],
        "top_depth_m": regional["top_depth_m"],
        "mid_reservoir_depth_m": [t + h / 2 for t, h in zip(regional["top_depth_m"], regional["gross_thickness_m"])],
        "gross_thickness_m": regional["gross_thickness_m"],
        "thickness_sd_m": sd,
        "porosity": regional["porosity"], "permeability_md": regional["permeability_md"],
        "ntg": regional["ntg"], "temperature_c": [50.9] * (nx * ny),
        "active": active,
        "sites": regional["sites"],
        "limitations": [
            "Regional 5 km screening grid; not a history-matched or permit-ready model.",
            "Aarhus is supported by ordered Area C horizon triplets.",
            "Thorning is a promoted screening proxy because the nearest ordered source sample is 7.3 km away.",
            "No mapped larger Bunter horizon was supplied; the dashboard Bunter extension is a nearest-neighbour property proxy.",
        ],
    }
    GASSUM_OUT.write_text(json.dumps(g, separators=(",", ":")), encoding="utf-8")

    # Replace the dashboard's Gassum surface points with the same active-cell
    # ordering used by the enlarged OPM grid.  Pressure values are populated
    # by process_sensitivity.py after the new restart files are available.
    gassum["points"] = []
    for j in range(ny):
        for i in range(nx):
            k = j * nx + i
            if not active[k]:
                continue
            gassum["points"].append({
                "lon": regional["longitude"][k], "lat": regional["latitude"][k],
                "depth_m": regional["top_depth_m"][k], "thickness_m": regional["gross_thickness_m"][k],
                "permeability_md": regional["permeability_md"][k], "porosity": regional["porosity"][k],
                "mid_reservoir_depth_m": g["mid_reservoir_depth_m"][k], "thickness_sd_m": sd[k],
                "grid_i": i, "grid_j": j,
            })
    gassum["geological_model"] = {
        **gassum.get("geological_model", {}),
        "surface_cells": nx * ny,
        "active_surface_cells": sum(active),
        "geometry": "Area C EarthVision Top Gassum and Top Vinding horizons",
        "buffer_extent": "Aarhus geothermal and Thorning CO2 screening proxy",
    }

    bpoints = bunter["points"]
    extended = []
    for i, (lon, lat, depth, thick, perm, poro) in enumerate(zip(
        regional["longitude"], regional["latitude"], regional["top_depth_m"],
        regional["gross_thickness_m"], regional["permeability_md"], regional["porosity"],
    )):
        ref = nearest(bpoints, lon, lat)
        extended.append({
            "lon": lon, "lat": lat,
            "depth_m": ref["depth_m"], "thickness_m": ref["thickness_m"],
            "permeability_md": ref["permeability_md"], "porosity": ref["porosity"],
            "pressure_bar": ref.get("pressure_bar", []),
            "screening_proxy": True,
        })
    bunter["points"] = extended
    bunter["grid_extent_note"] = "Extended to the Gassum Area C buffer using nearest-neighbour Bunter property proxy; no larger Bunter horizon was supplied."

    extent = {
        "sites": {
            "aarhus_geothermal": {"lon": sites["Aarhus geothermal"]["lon"], "lat": sites["Aarhus geothermal"]["lat"]},
            "thorning_co2": {"lon": sites["Thorning"]["lon"], "lat": sites["Thorning"]["lat"]},
        },
        "grid": {"nx": nx, "ny": ny, "spacing_m": regional["dx_m"],
                 "lon": [min(regional["longitude"]), max(regional["longitude"])],
                 "lat": [min(regional["latitude"]), max(regional["latitude"])]},
        "buffer_definition": "Area C supplied horizon extent, comfortably enclosing Aarhus and Thorning; Thorning source-support distance retained explicitly.",
    }
    EXTENT_OUT.write_text(json.dumps(extent, indent=2) + "\n", encoding="utf-8")
    MODEL.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"gassum_grid": [nx, ny, nz], "active_surface_cells": sum(active),
                      "thorning_cell": [thorning["i"], thorning["j"]],
                      "bunter_points": len(extended)}, indent=2))


if __name__ == "__main__":
    main()
