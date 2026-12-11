"""Promote the validated enlarged-grid OPM sensitivity output into the app model."""

import json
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
        "thorning_co2": {"well": "THORNING", "rate_mt_yr": 1.0, "status": "screening proxy"},
        "voldum_co2": {"well": "VOLDUM", "rate_mt_yr": 1.0, "status": "downflank screening proxy"},
        "aarhus_geothermal": {
            "producer": "AARP", "injector": "AARI", "rate_m3_day": 2400,
            "description": "Skejby doublet representing the northern Aarhus Innargi/Kredsløb system; no thermal breakthrough model",
            "network_sites": ["Skejby", "Aarhus north", "Aarhus south"],
            "network_status": "three-facility city network represented by one simulated doublet",
        },
    }
    geology = json.loads((ROOT / "opm" / "data" / "gassum-geological-grid.json").read_text(encoding="utf-8"))
    skejby = next(site for site in geology["sites"] if site["name"] == "Aarhus geothermal")
    extended["operations"]["aarhus_geothermal"].update(lon=skejby["lon"], lat=skejby["lat"])
    extended["grid_extent"] = {
        "grid_shape": [geology["nx"], geology["ny"], geology["nz"]],
        "longitude": [min(geology["longitude"]), max(geology["longitude"])],
        "latitude": [min(geology["latitude"]), max(geology["latitude"])],
        "buffer_sites": ["Aarhus geothermal", "Thorning CO2 screening proxy"],
    }
    extended["sensitivity"] = {
        "paired": result["paired"], "ranges": result["ranges"],
        "reference": result["reference"], "qa": result["qa"],
        "methodology": result["methodology"], "unresolved": result["unresolved"],
    }
    extended["limitations"] = [
        "Area C iter-2 2 km screening grid; not a history-matched or permit-ready model.",
        "Aarhus geothermal represents the Innargi/Kredsløb northern Skejby system; the wider three-facility city network is metadata only.",
        "Gassum, Thorning and Voldum are explicit downflank CO2 injection screening placements; plume migration and capillary trapping remain simplified.",
        "Karlebo is mapped from the supplied Area C iter-2 horizon; Fjerritslev is the top seal.",
        "The pressure response is from the 95-case OPM run set; geothermal water and Thorning CO2 are included in every deck.",
    ]
    for index, reservoir in enumerate(model["reservoirs"]):
        if reservoir["id"] == "gassum":
            model["reservoirs"][index] = extended
            break
    else:
        model["reservoirs"].insert(0, extended)
    model["model_version"] = "pressure-space-opm-iter2-buffer-0.15.0"
    model["source_model_version"] = "Area C iter-2 Gassum/Karlebo/Vinding horizons with Fjerritslev top seal and Aarhus–Thorning buffer"
    model["ensemble_size"] = 60
    MODEL.write_text(json.dumps(model, separators=(",", ":")), encoding="utf-8")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["model_version"] = model["model_version"]
    manifest["source_model_version"] = model["source_model_version"]
    manifest["expanded_sensitivity"] = {
        "cases": 95, "joint_lhs_cases": 60, "paired_cases": 35,
        "grid": [geology["nx"], geology["ny"], geology["nz"]],
        "operations": ["Gassum CO2", "Thorning CO2", "Voldum CO2", "Aarhus geothermal Skejby doublet", "Aarhus three-facility district-heating network"],
    }
    manifest["limitations"] = list(dict.fromkeys(manifest.get("limitations", []) + [
        "Thorning is promoted as a screening proxy beyond the conservative horizon source-support radius.",
        "Karlebo uses the supplied Area C iter-2 horizon and Fjerritslev is treated as top seal.",
    ]))
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"model_version": model["model_version"], "gassum_points": len(extended["points"]),
                      "lhs_cases": extended["ensemble_size"], "paired_cases": len(result["paired"])}, indent=2))


if __name__ == "__main__":
    main()
