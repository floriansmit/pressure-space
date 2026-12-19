"""Export switch-specific, paired and LHS results from site_scenarios.py."""

import hashlib
import json
import re
from pathlib import Path
import numpy as np
from resdata.resfile import ResdataFile
from resdata.summary import Summary
from site_scenarios import OUT, PLANTS, MODES, cases, scenario

DATA = Path("dist/data")
VERSION = "pressure-space-opm-sites-0.20.0"
GAS = ("INJ1", "THORNING", "VOLDUM")


def write(path, data):
    path.write_text(
        json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )


def metrics(case, mode):
    folder = OUT / mode / case["run_id"]
    digest = (folder / "success").read_text()
    assert hashlib.sha256(scenario(case, mode).encode()).hexdigest() == digest
    summary = Summary(str(folder / "RUN.SMSPEC"))
    vector = summary.numpy_vector
    volumes = {w: float(vector("WGIT:" + w)[-1]) for w in GAS}
    bits = "000" if mode == "control" else "1" + mode
    for bit, vol in zip(bits, volumes.values()):
        assert vol > 0 if bit == "1" else vol == 0, (folder, vol)
    years = case["parameters"]["injection_years"]
    energy = {}
    for plant in PLANTS:
        injected = vector("WWIT:" + plant + "I")
        produced = vector("WWPT:" + plant + "P")
        np.testing.assert_allclose(injected, produced, atol=5)
        np.testing.assert_allclose(injected[-1], 2400 * 365 * years, rtol=0.0001)
        head = vector("WBHP:" + plant + "I") - vector("WBHP:" + plant + "P")
        energy[plant] = float(np.dot(np.diff(injected, prepend=0), head) / 25.2)
    if mode == "control":
        return energy
    density = float(
        re.search(
            r"The surface density of CO2 is ([0-9.]+)",
            (folder / "flow.log").read_text(),
        )[1]
    )
    return energy, dict(
        run_id=case["run_id"],
        deck_sha256=digest,
        actual_gas_injection_sm3=volumes,
        actual_injected_co2_mt=sum(volumes.values()) * density / 1e9,
    )


def export(mode, runs, controls, points, years):
    samples, paired, audit, power = [], [], [], {}
    for c in runs:
        name = c["run_id"]
        energy, qa = metrics(c, mode)
        power[name] = dict(
            years=c["parameters"]["injection_years"],
            **{p: round(energy[p] - controls[name][p], 4) for p in PLANTS},
        )
        rst = ResdataFile(str(OUT / mode / name / "RUN.UNRST"))

        def pressure(i):
            return (
                rst.iget_named_kw("PRESSURE", i)
                .numpy_view()
                .astype(float)
                .reshape(6, len(points))
            )

        initial = pressure(0)
        values = np.stack([(pressure(i) - initial).mean(axis=0) for i in years], axis=1)
        assert np.isfinite(values).all()
        qa["maximum_pressure_change_bar"] = float(values.max())
        audit.append(qa)
        if c["group"] == "expanded_lhs":
            samples.append(values)
        else:
            params = dict(
                c["parameters"],
                beta_rate_mt_yr=int(mode[0]),
                zeta_rate_mt_yr=int(mode[1]),
            )
            paired.append(
                dict(
                    run_id=name,
                    parameter=c["parameter"],
                    level=c["level"],
                    parameters=params,
                    pressure=values.round(5).tolist(),
                    actual_injected_co2_mt=qa["actual_injected_co2_mt"],
                )
            )
    assert len(samples) == 60 and len(paired) == 33
    quantiles = (
        np.quantile(samples, [0.1, 0.5, 0.9], axis=0)
        .transpose(1, 2, 0)
        .round(5)
        .tolist()
    )
    result = dict(
        mode=mode,
        version=VERSION,
        pressure=quantiles,
        paired=paired,
        qa=audit,
        power=power,
    )
    if mode != "00":
        write(DATA / f"sites-{mode}.json", result)
    print(mode, len(audit), "cases verified", flush=True)
    return result


def main():
    model = json.loads((DATA / "pressure-model.json").read_text())
    r = next(r for r in model["reservoirs"] if r["id"] == "gassum")
    grid = json.loads(Path("opm/data/gassum-geological-grid.json").read_text())
    assert [p["grid_j"] * grid["nx"] + p["grid_i"] for p in r["points"]] == list(
        np.flatnonzero(grid["active"])
    )
    runs = cases()
    controls = {c["run_id"]: metrics(c, "control") for c in runs}
    for mode in MODES[:4]:
        result = export(mode, runs, controls, r["points"], r["times_years"])
        if mode == "00":
            for point, values in zip(r["points"], result.pop("pressure")):
                point["pressure_bar"] = values
            r["sensitivity"].update(result)
    model["model_version"] = VERSION
    r["limitations"] = [
        s
        for s in r["limitations"]
        if "95-case" not in s and not s.startswith("All four doublets")
    ]
    r["limitations"].append(
        "All four doublets are simulated together. B, C and D are hypothetical. Electricity compares against matched runs with all gas injection shut."
    )
    for site in ("thorning_co2", "voldum_co2"):
        r["operations"][site]["default_enabled"] = False
    r["operations"]["heating_doublets"] = {
        k: dict(producer=[i, j], injector=[i + 1, j], rate_m3_day=2400)
        for k, (i, j) in PLANTS.items()
    }
    for p in r["storage_projects"]:
        p["enabled"] = p["id"] == "alpha"
    s = r["sensitivity"]

    # Retain the single-plant download for the default (Alpha-only) setting.
    def impact(row):
        return dict(
            extra_kwh=row["AAR"],
            years=row["years"],
            mean_kw=row["AAR"] / (8760 * row["years"]),
        )

    legacy = {name: impact(row) for name, row in s["power"].items()}
    reference = legacy["REFERENCE"]
    control = controls["REFERENCE"]["AAR"]
    write(
        DATA / "skejby-pumping.json",
        dict(
            **reference,
            efficiency=0.7,
            control_bhp_kwh=control,
            combined_bhp_kwh=control + reference["extra_kwh"],
        ),
    )
    quantiles = {
        p: {
            key: float(
                np.percentile(
                    [
                        row[key]
                        for name, row in legacy.items()
                        if name.startswith("LHS_")
                    ],
                    p,
                )
            )
            for key in ("extra_kwh", "mean_kw")
        }
        for p in (10, 50, 90)
    }
    write(
        DATA / "skejby-cases.json", dict(mode="00", cases=legacy, quantiles=quantiles)
    )
    write(DATA / "pressure-model.json", model)
    write(
        DATA / "sensitivity-pressure.json",
        dict(reservoir={k: v for k, v in r.items() if k != "sensitivity"}, **s),
    )
    manifest = json.loads((DATA / "model-manifest.json").read_text())
    manifest["model_version"] = VERSION
    manifest["limitations"] = r["limitations"]
    manifest["browser_combination_method"] = (
        "Direct OPM outputs. Two bits indicate Beta and Zeta. Alpha is always on."
    )
    manifest["expanded_sensitivity"] = manifest["ensemble"] = dict(
        joint_lhs_cases=60,
        paired_cases=33,
        cases_per_mode=93,
        modes=MODES[:4],
        water_only_controls=93,
        total_runs=465,
        grid=[46, 49, 6],
        doublets=r["operations"]["heating_doublets"],
    )
    manifest["artifacts"]["ensemble_runner"] = "../../opm/site_scenarios.py"
    reference = scenario(next(c for c in runs if c["run_id"] == "REFERENCE"), "00")
    manifest["wells"]["locations"] = [
        dict(name=w, opm_i=int(i), opm_j=int(j))
        for w, i, j in re.findall(r"(?m)^(\w+) '\w+' (\d+) (\d+) ", reference)
    ]
    (DATA.parent / "model/GASSUM_REFERENCE.DATA").write_text(reference)
    (DATA / "model-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
