"""Promote the validated enlarged-grid OPM sensitivity output into the app model."""

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "dist" / "data" / "pressure-model.json"
RESULT = ROOT / "dist" / "data" / "sensitivity-pressure.json"
MANIFEST = ROOT / "dist" / "data" / "model-manifest.json"


def main() -> None:
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    prior = next(r for r in model["reservoirs"] if r["id"] == "gassum")
    extended = result["reservoir"]
    extended["id"] = "gassum"
    extended["name"] = "Gassum Formation · enlarged Aarhus–Thorning sensitivity"
    extended["storage_projects"] = prior.get("storage_projects", [])
    extended["fault_scenarios"] = prior.get("fault_scenarios", {})
    extended["geological_model"] = prior.get("geological_model", {})
    extended["operations"] = {
        "gassum_co2": {"well": "INJ1", "rate_mt_yr": 1.0},
        "thorning_co2": {
            "well": "THORNING",
            "rate_mt_yr": 1.0,
            "status": "screening proxy",
        },
        "voldum_co2": {
            "well": "VOLDUM",
            "rate_mt_yr": 1.0,
            "status": "downflank screening proxy",
        },
        "aarhus_geothermal": {
            "producer": "AARP",
            "injector": "AARI",
            "rate_m3_day": 2400,
            "description": "Skejby doublet representing the northern Aarhus Innargi/Kredsløb system; no thermal breakthrough model",
            "network_sites": ["Skejby", "Aarhus north", "Aarhus south"],
            "network_status": "three-facility city network represented by one simulated doublet",
        },
    }
    geology = json.loads(
        (ROOT / "opm" / "data" / "gassum-geological-grid.json").read_text(
            encoding="utf-8"
        )
    )
    # Keep display geometry out of the OPM point index and pressure arrays.
    extended["inactive_columns"] = [
        dict(grid_i=k % geology["nx"], grid_j=k // geology["nx"],
             lon=geology["longitude"][k], lat=geology["latitude"][k],
             depth_m=geology["top_depth_m"][k], thickness_m=geology["gross_thickness_m"][k],
             original_thickness_weight=geology["original_thickness_weight"][k],
             inactive=True)
        for k, active in enumerate(geology["active"]) if not active
    ]
    skejby = next(
        site for site in geology["sites"] if site["name"] == "Aarhus geothermal"
    )
    extended["operations"]["aarhus_geothermal"].update(
        lon=skejby["lon"], lat=skejby["lat"]
    )
    extended["grid_extent"] = {
        "grid_shape": [geology["nx"], geology["ny"], geology["nz"]],
        "longitude": [min(geology["longitude"]), max(geology["longitude"])],
        "latitude": [min(geology["latitude"]), max(geology["latitude"])],
        "buffer_sites": ["Aarhus geothermal", "Thorning CO2 screening proxy"],
    }
    extended["sensitivity"] = {
        "paired": result["paired"],
        "ranges": result["ranges"],
        "reference": result["reference"],
        "qa": result["qa"],
        "methodology": result["methodology"],
        "unresolved": result["unresolved"],
    }
    extended["limitations"] = [
        "Well-tied iter-2 grid. Local correction at Hobro and interpolated thickness where the Thorning horizons cross.",
        "Aarhus geothermal represents the Innargi/Kredsløb northern Skejby system; the wider three-facility city network is metadata only.",
        "Gassum, Thorning and Voldum are explicit downflank CO2 injection screening placements; plume migration and capillary trapping remain simplified.",
        "Karlebo is a proxy derived from the relative iter-2 TS-15 position between Fjerritslev and Gassum.",
        "The pressure response is from the 95-case OPM run set; geothermal water and Thorning CO2 are included in every deck.",
    ]
    for index, reservoir in enumerate(model["reservoirs"]):
        if reservoir["id"] == "gassum":
            model["reservoirs"][index] = extended
            break
    else:
        model["reservoirs"].insert(0, extended)
    model["model_version"] = "pressure-space-opm-iter2-tied-0.18.0"
    model["source_model_version"] = (
        "Well-tied Area C iter-2 Gassum and Vinding with original thickness south of Randers, local Fjerritslev fallback and Karlebo proxy"
    )
    model["ensemble_size"] = 60
    MODEL.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["model_version"] = model["model_version"]
    manifest["source_model_version"] = model["source_model_version"]
    manifest["expanded_sensitivity"] = {
        "cases": 95,
        "joint_lhs_cases": 60,
        "paired_cases": 35,
        "grid": [geology["nx"], geology["ny"], geology["nz"]],
        "operations": [
            "Gassum CO2",
            "Thorning CO2",
            "Voldum CO2",
            "Aarhus geothermal Skejby doublet",
            "Aarhus three-facility district-heating network",
        ],
    }
    nx, ny, nz = extended["grid_extent"]["grid_shape"]
    points = extended["points"]

    def span(field):
        values = [p[field] for p in points]
        return [round(min(values), 2), round(max(values), 2)]

    manifest["grid"].update(
        dimensions=dict(
            nx=nx, ny=ny, nz=nz, surface_cells=nx * ny, active_cells=len(points) * nz
        ),
        active_top_depth_m_range=span("depth_m"),
        gross_thickness_m_range=span("thickness_m"),
        original_thickness_columns=geology["original_thickness_weight"].count(1),
        blended_thickness_columns=geology["original_thickness_weight"].count(0.5),
        hobro_corrected_columns=sum(geology["hobro_correction"]),
        original_seal_columns=sum(geology["seal_fallback"]),
        interpolated_active_columns=sum(p["interpolated_thickness"] for p in points),
        inactive_rule="Exclude top shallower than 800 m or reservoir or overburden interval below 20 m.",
    )
    reference = ROOT / "opm/lhs-project-randers-v3/REFERENCE/REFERENCE.DATA"
    shutil.copyfile(reference, ROOT / "dist/model/GASSUM_REFERENCE.DATA")
    manifest["wells"]["locations"] = [
        dict(name=name, opm_i=int(i), opm_j=int(j))
        for name, i, j in re.findall(
            r"(?m)^(\w+) '(?:STORAGE|AARHUS)' (\d+) (\d+) ", reference.read_text()
        )
    ]
    manifest["artifacts"].update(
        geological_exporter="../../opm/rebuild_buffer_grids.py",
        ensemble_runner="../../opm/sensitivity_program.py",
    )
    manifest["limitations"] = [
        s
        for s in manifest["limitations"]
        if not s.startswith(
            (
                "Thorning is",
                "Well-tied Area C 2 km",
                "No larger Bunter",
                "Karlebo uses",
                "The ensemble does",
                "Only the five",
            )
        )
    ]
    manifest["limitations"] = list(
        dict.fromkeys(manifest["limitations"] + extended["limitations"])
    )
    manifest["cross_section_export"]["legacy_grid_only"] = True
    ref = result["reference"]
    manifest["property_model"].update(
        source="Supplied Gassum well PHIE, Vshale and PERM_GEUS curves",
        sampling="Depth trend at the well-tied column midpoint. Uniform NTG.",
        horizontal_permeability_md_active_range=span("permeability_md"),
        porosity_active_range=span("porosity"),
        net_to_gross_active_range=[0.72, 0.72],
        vertical_to_horizontal_permeability_ratio=ref[
            "vertical_to_horizontal_perm_ratio"
        ],
        rock_compressibility_bar_inverse=ref["rock_compressibility_per_bar"],
    )
    manifest["boundary_conditions"][
        "lateral"
    ] = "Edge pore volume multiplier 1000 in the reference case, applied once at corners."
    manifest["initial_conditions"].update(
        temperature_c=ref["temperature_c"],
        temperature_method="Reference sensitivity case",
    )
    manifest["relative_permeability"] = dict(
        method="Corey drainage",
        reference={
            k: ref[k]
            for k in (
                "irreducible_water",
                "gas_endpoint",
                "water_exponent",
                "gas_exponent",
                "capillary_pressure_bar",
            )
        },
    )
    manifest["schedule"]["injection_durations_years"] = sorted(
        {
            case["parameters"]["injection_years"]
            for case in json.loads(
                (reference.parents[1] / "manifest.json").read_text()
            )["cases"]
        }
    )
    manifest["browser_combination_method"] = (
        "Joint three-injector simulations with Skejby. Browser adjustments are screening estimates."
    )
    manifest["ensemble"] = manifest["expanded_sensitivity"]
    manifest["percentile_semantics"] = result["methodology"]
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "model_version": model["model_version"],
                "gassum_points": len(extended["points"]),
                "lhs_cases": extended["ensemble_size"],
                "paired_cases": len(result["paired"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
