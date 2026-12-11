"""Run from the repo root. Match the three-site reference, closing only gas wells."""
from pathlib import Path
import json
import re
import subprocess
import os
import numpy as np
from resdata.summary import Summary

reference = Path("opm/lhs-project-iter2-three-site-v2/REFERENCE")
folder = Path("opm/runs/skejby-only")
folder.mkdir(parents=True, exist_ok=True)
deck = folder / "SKEJBY.DATA"
source = (reference / "REFERENCE.DATA").read_text()
control, changes = re.subn(r"(?m)^(INJ1|THORNING|VOLDUM) GAS OPEN RATE \d+ ", r"\1 GAS SHUT RATE 0 ", source)
assert changes == 3
deck.write_text(control)
command = ["flow", deck.name]
if os.name == "nt":
    command = ["wsl.exe", "-d", "Ubuntu-24.04", "--", *command]
with (folder / "flow.log").open("w") as log:
    subprocess.run(command, cwd=folder, stdout=log, stderr=subprocess.STDOUT, check=True)

models = [Summary(str(path)) for path in (reference / "output/REFERENCE.SMSPEC", folder / "SKEJBY.SMSPEC")]
def series(model, key):
    return model.numpy_vector(key)

# Integrate each history on its own adaptive time steps using actual water
# volume and end-of-step bottom-hole pressure. bar m³ / 36 = hydraulic kWh.
energy = []
for index, model in enumerate(models):
    injected = series(model, "WWIT:AARI")
    produced = series(model, "WWPT:AARP")
    assert np.allclose(injected, produced, atol=5)
    assert np.isclose(injected[-1], 2400 * 365 * 20)
    for well in ("INJ1", "THORNING", "VOLDUM"):
        gas = series(model, "WGIT:" + well)[-1]
        assert gas > 0 if index == 0 else gas == 0
    head = series(model, "WBHP:AARI") - series(model, "WBHP:AARP")
    energy.append(float(np.dot(np.diff(injected, prepend=0), head) / (36 * .70)))
delta = energy[0] - energy[1]
result = dict(extra_kwh=delta, mean_kw=delta/(20*365*24), efficiency=.70, years=20,
              combined_bhp_kwh=energy[0], control_bhp_kwh=energy[1])
Path("dist/data/skejby-pumping.json").write_text(json.dumps(result, indent=2, allow_nan=False))
print(result)
