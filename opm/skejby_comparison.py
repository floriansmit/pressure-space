"""Compare each completed CO₂ case with its matched water-only doublet."""

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess

import numpy as np
from resdata.summary import Summary

ROOT = Path("opm/lhs-project-connectivity-v4")
OUTPUT = Path("dist/data/skejby-cases.json")


def pumping(summary, years):
    injected = summary.numpy_vector("WWIT:AARI")
    produced = summary.numpy_vector("WWPT:AARP")
    np.testing.assert_allclose(injected, produced, atol=5)
    np.testing.assert_allclose(injected[-1], 2400 * 365 * years, rtol=0.0001)
    head = summary.numpy_vector("WBHP:AARI") - summary.numpy_vector("WBHP:AARP")
    return float(np.dot(np.diff(injected, prepend=0), head) / (36 * 0.70))


def compare(case, reuse=False):
    name = case["run_id"]
    original = ROOT / name / (name + ".DATA")
    assert hashlib.sha256(original.read_bytes()).hexdigest() == case["deck_sha256"]
    source = original.read_text()
    pattern = r"(?m)^(\w+) GAS OPEN RATE \d+ "
    wells = re.findall(pattern, source)
    assert {"THORNING", "VOLDUM", "INJ1"}.issubset(wells)
    control = re.sub(pattern, r"\1 GAS SHUT RATE 0 ", source)
    folder = Path("opm/runs/skejby-connectivity-v4") / name
    folder.mkdir(parents=True, exist_ok=True)
    deck = folder / "CONTROL.DATA"
    if reuse:
        if (
            deck.read_text() != control
            or (folder / "CONTROL.UNSMRY").stat().st_mtime < deck.stat().st_mtime
        ):
            raise ValueError(f"Stale control for {name}")
    else:
        deck.write_text(control)
        command = ["flow", deck.name, "--threads-per-process=1"]
        if os.name == "nt":
            command = ["wsl.exe", "-d", "Ubuntu-24.04", "--", *command]
        with (folder / "flow.log").open("w") as log:
            subprocess.run(
                command, cwd=folder, stdout=log, stderr=subprocess.STDOUT, check=True
            )
    combined = Summary(str(original.parent / "output" / (name + ".SMSPEC")))
    alone = Summary(str(folder / "CONTROL.SMSPEC"))
    for well in wells:
        assert alone.numpy_vector("WGIT:" + well)[-1] == 0
    years = case["parameters"]["injection_years"]
    joint_kwh, control_kwh = pumping(combined, years), pumping(alone, years)
    delta = joint_kwh - control_kwh
    if name == "REFERENCE":
        OUTPUT.with_name("skejby-pumping.json").write_text(
            json.dumps(
                dict(
                    extra_kwh=delta,
                    mean_kw=delta / (years * 365 * 24),
                    efficiency=0.70,
                    years=years,
                    combined_bhp_kwh=joint_kwh,
                    control_bhp_kwh=control_kwh,
                ),
                indent=2,
                allow_nan=False,
            )
        )
    print(name, round(delta), flush=True)
    return name, dict(extra_kwh=delta, mean_kw=delta / (years * 365 * 24), years=years)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reuse", action="store_true", help="Read already simulated matched controls"
    )
    args = parser.parse_args()
    cases = json.loads((ROOT / "manifest.json").read_text())["cases"]
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = dict(pool.map(lambda c: compare(c, args.reuse), cases))
    lhs = [results[c["run_id"]] for c in cases if c["group"] == "expanded_lhs"]
    quantiles = {
        p: {
            k: float(np.percentile([r[k] for r in lhs], p))
            for k in ("extra_kwh", "mean_kw")
        }
        for p in (10, 50, 90)
    }
    OUTPUT.write_text(
        json.dumps(dict(cases=results, quantiles=quantiles), indent=2, allow_nan=False)
    )
