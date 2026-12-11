# Illustrative regional operating scenarios

These schedules are explicitly illustrative and do not reproduce operating
histories, actual well completions, licensed injection plans or storage capacities.

## Simulated schedules

| Scenario | Assumption |
| --- | --- |
| Gassum CO2 | 1 Mt/year for 20 model years, then 40 years shut-in |
| Geothermal reference | Thisted, Aarhus and Copenhagen each produce 100 m3/hour and reinject 100% for 30 years, then shut-in |
| High circulation | 200 m3/hour per doublet |
| Incomplete reinjection | 100 m3/hour production, 90% reinjection |
| Aquifer-support alternative | Edge-cell pore volumes multiplied by 100 instead of 1, once per edge cell |
| Stenlille methane | 0.5, 1 or 2 million Sm3/day, alternating 182.5 days injection and 182.5 days withdrawal for 20 years, then shut-in |

All cases span 60 model years of 365 days. Reports are every 182.5 days so the
app can show seasonal gas cycling. Gas injectors have a 350 bar maximum BHP;
methane withdrawal has a 50 bar minimum and geothermal production a 20 bar
minimum. Recorded volumes are exported so unmet rate targets are visible.
Surface volumes are used for water and gas schedules.

The CO2/brine model combines CO2 injection and water doublets in a single
coupled simulation. Its salinity is 1.5 mol NaCl/kg water and temperature 60 C;
CO2 dissolution, hysteresis and thermal transport are not enabled in this
regional experiment. The expanded Gassum sensitivity programme contains its
separate dissolution comparison. Geothermal results describe pressure only,
without cooling or thermal breakthrough. Doublets occupy separate 5 km cells;
their effective 5 km separation is a coarse-grid assumption, not actual well
geometry. All six reservoir layers are completed in geothermal and CO2 wells.

Methane cycling uses a separate gas/water model with explicit dry-gas PVDG and
water PVTW, rather than substituting CO2 properties. Methane is idealized with
Z=1 at 60 C, constant viscosity 0.015 cP and surface density 0.6773 kg/m3.
Water uses density 1050 kg/m3, viscosity 0.5 cP and compressibility 4.5e-5/bar
at 180 bar. A synthetic gas bank has SGAS=0.35 in the top two layers of the
single 5 km Stenlille grid column; the cycling well completes those layers.
This is a numerical cushion-gas assumption, not measured Stenlille inventory.
CO2 and methane are not mixed or superposed into a claimed coupled forecast.

## Geology and supported sites

The 72 x 59 x 6 grid uses the supplied direct-depth horizons, with 1,484 active
surface columns. Active cells require co-located ordered horizon triplets,
Gassum top >=100 m, Vinding depth <=6000 m, thickness >=20 m, and a valid source
sample within 3.5 km. These are explicit screening filters. The source-support
mask prevents extrapolating across large gaps. Shallow geothermal cells are
included; CO2 injection additionally requires top >=800 m and a Fjerritslev
seal interval >=20 m. Shared-node geometry is retained.

Gassum, Stenlille, Thisted, Aarhus and Copenhagen lie in the same supported
connected domain. Other reference storage sites remain map markers and are
labelled unsupported where supplied horizons/domain do not support simulation.
No wells are moved to distant active cells to force their inclusion. Rødby is
matched uniquely to the supplied well name ending in `dby-1`, whose original
name already contains a Unicode replacement character. Raw input files are
unchanged. The coordinate conversion uses ED50/UTM32 and the companion XML's
explicit datum shift (-87, -96, -120 m). Approximate town/site coordinates
remain approximate. Thisted's coordinate is from the supplied well tops.

The extra edge-storage alternative applies to 315 active perimeter columns,
including cells adjacent to holes in the source-support mask, exactly once per
column through all six layers. It does not target only the inactive rectangular
bounding box. The superseded bounding-box alternatives remain archived locally
and are excluded from the current manifest and app export.

Regional porosity and permeability use the existing Gassum calibration; NTG is
0.45 and Kv/Kh 0.1. Regional fault transmissibility is not parameterized. External
faces are closed; the edge-PV sensitivity represents conceptual extra storage.

## Pressure baseline and verification

Each fluid/boundary setting has a no-operation control with the same initial
state. The export reports signed six-layer arithmetic mean:

`p(operating scenario, time) - p(matched no-operation control, time)`.

This removes background relaxation of explicitly initialized pressure and the
synthetic gas bank. It is different from pressure relative to the initial state
alone. The app also supports differences between operating scenarios and shows
a reference curve. These are deterministic scenarios, without percentile claims.

The processor requires successful runs, unchanged deck/grid hashes, all 121
pressure fields (including initial), finite pressures, positive recorded volumes
for every operating well, and actual methane injection AND withdrawal. It checks
the consistency of field surface inventory minus cumulative injection plus
production, with a 1% rejection threshold. This is a numerical inventory-balance
diagnostic and does not validate the assumed site model.

## Reproduction

Prepare the grid with Python, NumPy, SciPy and pyproj (Windows works):

```powershell
python opm/prepare_regional_operations.py
```

Then use Ubuntu WSL with OPM bindings and Flow:

```bash
cd /mnt/d/python/pressure-space
python3 opm/regional_operations.py prepare
OMP_NUM_THREADS=2 python3 opm/regional_operations.py run --workers 2
python3 opm/process_regional_operations.py
```

Preparation requires a fresh output directory. The runner resumes completed,
hash-matching cases. Raw files stay under ignored `opm/lhs-project-regional-operations`.
The published-format output is `dist/data/regional-operations.json`.

In the app, select **Area C · illustrative regional operations**, then the
operating scenario and pressure comparison. The year slider uses half-year
steps, the pressure scale is signed, and 3D/sections are disabled for this
regional view until their geometry handling is extended beyond the Gassum grid.

Keyword definitions: [OPM PVDG](https://opm.github.io/opm-flow-editor-support/keywords/PVDG.html),
[OPM PVTW](https://opm.github.io/opm-flow-editor-support/keywords/PVTW.html),
[OPM WCONPROD](https://opm.github.io/opm-flow-editor-support/keywords/WCONPROD.html).
