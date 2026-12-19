"""Run four switch combinations and one water-only control for each realization.
Run from the repo root in Linux after sensitivity_program.py prepare.
"""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SOURCE = Path("opm/lhs-project-connectivity-v4")
OUT = Path("opm/lhs-project-switches-v5")
PLANTS = {"AAR": (33, 11), "RAN": (28, 26), "VIB": (9, 25), "SIL": (14, 9)}
MODES = ("00", "10", "01", "11", "control")


def cases():
    # The legacy extra INJ2/INJ3 experiments duplicated the named wells.
    return [
        c
        for c in json.loads((SOURCE / "manifest.json").read_text())["cases"]
        if c["parameter"] not in ("beta_rate_mt_yr", "zeta_rate_mt_yr")
    ]


def scenario(case, mode):
    name = case["run_id"]
    original = SOURCE / name / (name + ".DATA")
    assert hashlib.sha256(original.read_bytes()).hexdigest() == case["deck_sha256"]
    text = original.read_text().replace("8 30 2 6 /", "12 30 6 6 /", 1)
    assert not re.search(r"(?m)^INJ[23] ", text)

    def expand(match):
        line = match[0]
        rows = [line]
        for plant, (i, j) in list(PLANTS.items())[1:]:
            cell = f'{i + int(line.startswith("AARI"))} {j} '
            rows.append(
                re.sub(
                    r"\b3[34] 11 ",
                    cell,
                    line.replace("AARHUS", plant).replace("AAR", plant),
                )
            )
        return "\n".join(rows)

    text = re.sub(r"(?m)^AAR[PI] .*$", expand, text)
    for well, enabled in zip(
        ("INJ1", "THORNING", "VOLDUM"), "000" if mode == "control" else "1" + mode
    ):
        if enabled == "0":
            text, count = re.subn(
                r"(?m)^" + well + r" GAS OPEN RATE \d+ ",
                well + " GAS SHUT RATE 0 ",
                text,
            )
            assert count == 1
    return text


def execute(job):
    case, mode = job
    folder = OUT / mode / case["run_id"]
    folder.mkdir(parents=True, exist_ok=True)
    deck = scenario(case, mode)
    digest = hashlib.sha256(deck.encode()).hexdigest()
    marker = folder / "success"
    if marker.exists() and marker.read_text() == digest:
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "RUN.DATA"
        path.write_text(deck)
        with (folder / "flow.log").open("w") as log:
            subprocess.run(
                ["flow", path.name, "--threads-per-process=1"],
                cwd=tmp,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        for ext in (
            ["SMSPEC", "UNSMRY"] if mode == "control" else ["UNRST", "SMSPEC", "UNSMRY"]
        ):
            shutil.copyfile(path.with_suffix("." + ext), folder / ("RUN." + ext))
    marker.write_text(digest)
    print(mode, case["run_id"], flush=True)


if __name__ == "__main__":
    grid = json.loads(Path("opm/data/gassum-geological-grid.json").read_text())
    for i, j in PLANTS.values():
        for x in (i, i + 1):
            assert grid["active"][(j - 1) * grid["nx"] + x - 1]
    with ThreadPoolExecutor(22) as pool:
        list(
            pool.map(
                execute,
                [(case, mode) for mode in ("control", *MODES[:4]) for case in cases()],
            )
        )
