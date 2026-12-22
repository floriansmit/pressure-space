# PressureSpace

Interactive regional pressure-management screening for CO2 storage and
geothermal operations, backed by OPM Flow ensemble simulations.

**Live application:** https://floriansmit.github.io/pressure-space/

> [!IMPORTANT]
> **Visualization proof of concept—not a pressure-capacity assessment.**
> PressureSpace demonstrates an interactive workflow for exploring regional
> pressure interference, CO2 migration, faults and geothermal interactions.
> The pressure constraint in the interface is a user-configured illustrative
> threshold; it has not been calibrated to fracture pressure, fault
> reactivation or induced seismicity. The ensemble also does not sample all
> major uncertainties, including relative permeability and capillary pressure,
> aquifer support, structural and fault uncertainty, PVT, geomechanics or well
> performance. Results must not be interpreted as available storage capacity,
> a safe injection envelope, a forecast, or evidence for engineering,
> investment, permitting or regulatory decisions.

PressureSpace explores how injection projects, geothermal operations, and fault
transmissibility interact across a shared pressure system. It is designed as a
screening and scenario-comparison tool rather than a calibrated engineering or
permitting model.


## Expanded sensitivity workflow

The published main dataset now includes the completed Gassum sensitivity run.
The reproducible workflow is available in
[`opm/lhs_experiment.py`](opm/lhs_experiment.py). It prepares a 60-case
sampling design and individual OPM Flow decks, with a serial and resumable
workstation runner. The published Gassum view combines the joint 60-run LHS
quantiles with 33 reference and paired cases per injector configuration. The dimensions cover mapped
permeability, porosity, gross thickness, Kv/Kh, rock compressibility,
regional edge pore-volume support and categorical fault state.

The interface presents the Gassum OPM dataset and a Karlebo screening proxy. Relative-permeability, capillary-pressure and salinity results remain
subject to the limitations documented in the sensitivity programme.

See [LHS setup, commands and limitations](opm/LHS_README.md).

## What runs today

- The Gassum view uses the completed enlarged-buffer sensitivity dataset: 60 joint
  LHS runs plus 33 reference and paired cases per injector configuration, all carried through year 60.
- Alpha, Alpha + Beta, Alpha + Zeta and all three injectors each have
  a dedicated ensemble. Four geothermal doublets operate together. Each
  plant's electricity is compared with the same realization without CO₂.
- The OPM grid uses the DECODE EarthVision Top Gassum and Top Vinding surfaces.
  Gassum sand porosity is calculated from a robust depth trend fitted to the
  supplied wells at mid-reservoir TVDSS; permeability is calculated from 1,072
  paired PHIE–PERM_GEUS sand samples. Net-to-gross is fixed at 0.72.
- Shared-node `COORD`/`ZCORN` corner-point geometry keeps neighbouring cells
  hydraulically connected across mapped structural relief and avoids artificial
  stair-step pressure channels.
- The interface reads simulated cell pressure and `SGAS` directly from OPM
  restart files and exposes pressure P10/P50/P90 plus a CO2 plume layer.
- Every available duration has an explicit OPM shut-in schedule, so both
  pressure dissipation and CO2 plume migration continue to update throughout
  the post-injection period. The interface offers only the five simulated
  durations rather than interpolating between nonlinear plume outcomes.
- The same selector exposes marginal P10/P50/P90 porosity, permeability and
  gross-thickness inputs. Geological properties retain a fixed P10–P90 colour
  scale while the percentile changes; mapped structural depth remains fixed.
- The map includes wheel/button zoom, drag pan, OpenStreetMap, four geological
  model properties, eight supplied legacy wells, 29 supplied fault traces, and
  a connected-surface 3D top-structure view. The 3D view follows the geothermal
  explorer controls: orbit/scroll navigation, zoom buttons, top and reset
  camera presets, selectable surface/fault/well layers, vertical exaggeration,
  labelled well paths, and click-to-inspect cells.
- An optional A–A′ cross section opens beneath the map. It samples the actual
  six-layer structural grid and lazy-loads layer-resolved OPM pressure and gas
  saturation for the active duration, fault state and project combination.
  Fault intersections, nearby legacy wells and storage locations are shown in
  the section, and users can replace the default line with two map clicks.
  The section supports button and mouse-wheel zoom up to 8×, with cursor-centred
  wheel zoom and a Fit control to restore the complete A–A′ line.
- The year control includes Play/Pause and 0.5×, 1×, 2× and 4× speeds; map,
  section, plume and selected-cell metrics remain synchronized during playback.
- All 29 supplied faults are represented together as vertical Gassum baffles.
  Every trace receives the selected open (1.0), semi-open (0.05), or closed
  (0.0001) transmissibility multiplier.
- Storage Alpha and Beta are explicit screening placements. Storage Zeta is at
  Cell 192 (OPM I=30, J=5 on the geological grid). They are not optimized or
  proposed development locations.
- Beta and Zeta can each be screened at 1, 2, or 3 Mt CO2/year. The browser
  superposes their 1 Mt/year OPM response increments on Alpha; this is a fast
  screening approximation rather than a fully coupled nonlinear combination.
- Gassum is screened against the 800 m supercritical-CO2 depth rule.
- The Decision economics panel is a transparent site screen: average completion
  depth drives a simplified injector/monitoring-well CAPEX, geology quality
  reduces the fraction of injected CO₂ counted as safely stored, and rate,
  viscosity and electricity price drive pumping OPEX. CO₂ value is applied only
  to the safely stored amount. These are directional comparisons, not project
  finance, a storage permit, or a geomechanical safety assessment.
- The constraint stack currently activates only the configurable pressure
  headroom screen. Fracture/caprock margin, injectivity/BHP, fault reactivation,
  pressure footprint, plume containment, well integrity and monitoring triggers
  are displayed as future placeholders until their required inputs are available.
- `opm/build_deck.py` generates the geological regional model with configurable
  rate, duration, property perturbations and fault state.

## Model transparency

The application includes a **Model assumptions** panel with the inputs and
boundary conditions used by the Gassum OPM ensemble. Reproducibility artifacts
are published with the site:

- [`dist/model/MODEL_ASSUMPTIONS.md`](dist/model/MODEL_ASSUMPTIONS.md) — readable technical disclosure;
- [`dist/data/model-manifest.json`](dist/data/model-manifest.json) — machine-readable parameters and limitations;
- [`dist/model/GASSUM_REFERENCE.DATA`](dist/model/GASSUM_REFERENCE.DATA) — generated reference OPM deck; and
- [`opm/data/gassum-geological-grid.json`](opm/data/gassum-geological-grid.json) — compact mapped grid input; and
- [`opm/data/gassum-petrophysics-calibration.json`](opm/data/gassum-petrophysics-calibration.json) — well observations, fitted depth trend and porosity–permeability transform;
- [`opm/`](opm/) — geological exporter, deck generator and ensemble runners.

The disclosure distinguishes the user-configured pressure screening limit from
a calibrated geomechanical, fracture-pressure, or fault-reactivation limit.

Generate the browser dataset:

```powershell
uv run python simulation/generate_ensemble.py
```

Rebuild the Gassum petrophysical calibration and OPM grid from the parent
DECODE workspace:

```powershell
uv run python opm/calibrate_gassum_petrophysics.py
uv run python opm/export_geological_grid.py
```

Generate an individual OPM deck:

```powershell
uv run python opm/build_deck.py --rate 1.2 --years 20
```

Run and merge the fault/interference OPM ensemble from Ubuntu WSL:

```bash
cd /mnt/c/GGS/decode-3d/sites/decode-pressure/opm
python3 run_interference_scenarios.py
```

## Run locally

For editable Alpha injection rate, on/off state and duration, and an all-geothermal
off switch backed by exact LHS simulations, run:

```powershell
python opm/serve_operating_scenarios.py --port 4177 --workers 8
```

Open http://127.0.0.1:4177/, choose operating settings and click **Apply operating
settings**. Cached combinations load immediately; new ones run OPM locally with
progress reporting. Geothermal off means zero production and reinjection at all
four plants. See [operating controls](opm/OPERATING_CONTROLS.md).

The operating catalogue covers **1, 2 and 3 Mt/year** for **20, 25, 30, 35 and
40 years**, with geothermal plants on and off and Beta/Zeta off. Each setting
has directly simulated 60-run LHS pressure quantiles. The 285 bar well-pressure
limit may curtail delivery; recorded Alpha injection totals are shown in the
app. Use the rate preset buttons, duration slider and **Apply operating settings**.

From the repository root:

```powershell
node scripts/serve-preview.mjs 4176
```

Then open http://127.0.0.1:4176/.

## GitHub Pages

Pushes to `main` automatically publish the contents of `dist/` through the
GitHub Actions workflow in `.github/workflows/pages.yml`.

- Repository: https://github.com/floriansmit/pressure-space
- Published site: https://floriansmit.github.io/pressure-space/

## Install OPM on Windows

PressureSpace runs OPM Flow in Ubuntu on WSL2. OPM is not a native Windows
executable, so install WSL2 first and run the simulator from the Ubuntu shell.
The commands below target Ubuntu 24.04, which has official OPM binary packages.

### 1. Install WSL2 and Ubuntu 24.04

Open **PowerShell as Administrator** and run:

```powershell
wsl --install --distribution Ubuntu-24.04
```

Restart Windows when prompted. Then launch **Ubuntu 24.04** from the Start menu
and create the Linux username and password requested by Ubuntu. Confirm that
the distribution is using WSL2 from PowerShell:

```powershell
wsl --list --verbose
wsl --set-version Ubuntu-24.04 2
```

If `wsl --install` is unavailable, enable the Windows features requested by
Windows, restart, and run the command again. Microsoft’s current WSL
instructions are available at <https://learn.microsoft.com/windows/wsl/install>.

### 2. Install OPM Flow in Ubuntu

Run the following commands in the **Ubuntu** terminal, not PowerShell:

```bash
sudo apt update
sudo apt install -y software-properties-common
sudo add-apt-repository -y ppa:opm/ppa
sudo apt update
sudo apt install -y mpi-default-bin libopm-simulators-bin \
  python3-opm-common python3-opm-simulators
```

The packages include the `flow` executable and the optional Python bindings.
Verify the installation:

```bash
command -v flow
flow --version
```

The package names and repository are documented by OPM at
<https://opm-project.org/?page_id=245>.

### 3. Run this repository with OPM

The Windows checkout is available inside WSL under `/mnt`. From Ubuntu:

```bash
cd /mnt/d/python/pressure-space
python3 opm/build_deck.py --rate 1.2 --years 20
flow opm/runs/GASSUM_BASE.DATA --output-dir=opm/runs/output
```

To run the repository’s ensemble workflow:

```bash
cd /mnt/d/python/pressure-space
python3 opm/sensitivity_program.py prepare
python3 opm/site_scenarios.py
python3 opm/export_site_scenarios.py
```

If the repository is stored on another Windows drive, replace `/mnt/d` with
the corresponding WSL mount (for example, `C:\\` is `/mnt/c`).

The helper script [`opm/install-opm-ubuntu.sh`](opm/install-opm-ubuntu.sh)
performs the OPM package installation step from Ubuntu:

```bash
cd /mnt/d/python/pressure-space
bash opm/install-opm-ubuntu.sh
```

The well-tied Area C iter-2 grid has 46 × 49 × 6 cells (12,192 active).
See the [grid assumptions](dist/model/MODEL_ASSUMPTIONS.md) for Hobro-1,
the interpolated Thorning scenario and the Karlebo proxy.

The published run dataset is the processed, browser-ready output in
`dist/data/sensitivity-pressure.json` and the merged `gassum` entry in
`dist/data/pressure-model.json`. The three additional settings load from `dist/data/sites-{10,01,11}.json`.
Run the export with NumPy and resdata installed. The 465 raw Flow outputs
remain local. Keep the existing prepared source decks when resuming.

## Area C regional pressure-interference model

The repository also contains a larger regional screening model built from the
supplied Area C EarthVision horizons and well tops. The Area C horizon exports
are 284 × 232 at approximately 2.5 km spacing, but using that resolution would
create roughly 66,000 horizontal columns before adding vertical layers. The
regional model therefore uses a 5 km × 5 km grid with six layers:

- 58 × 55 × 6 cells (19,140 total cells); and
- 1,953 active surface columns after the 800 m depth, gross-thickness and
  caprock-thickness screening.

This resolution is intended to show pressure interference over roughly
100–300 km while keeping multi-site OPM runs practical. It is not intended to
resolve near-well injectivity, faults at field scale, or plume geometry around
individual wells.

The builder uses the supplied depth-domain Top Fjerritslev, Top Gassum and Top
Vinding horizons directly in metres TVDSS; no TWT-to-depth conversion is
performed. Before resampling, it keeps only co-located, stratigraphically
ordered horizon triplets and excludes EarthVision no-data/sentinel values.
Top Fjerritslev is used as the seal horizon and as an additional
caprock-thickness screening check. NTG and temperature currently use regional
screening defaults because a complete Area C property cube is not included
with the horizon files.

Regenerate the regional grid and site inventory:

```powershell
uv run python opm/build_regional_area_c.py
```

Generate a multi-site regional OPM deck, with all active in-domain reference
sites injecting 1 Mt CO2/year each:

```powershell
uv run python opm/build_regional_deck.py --years 20 --injection-years 20 --output opm/runs/AREA_C_REGIONAL.DATA
```

Generate a smaller scenario using selected sites:

```powershell
uv run python opm/build_regional_deck.py --sites "Gassum,Stenlille,Aarhus geothermal" --rate 1 --years 20 --injection-years 10 --output opm/runs/AREA_C_GASSUM_STENLILLE_AARHUS.DATA
```

The generated site inventory includes the Energistyrelsen storage structures
Gassum, Thorning, Havnsø, Stenlille, Rødby, Jammerbugt, Lisa and Inez, plus
Thisted, Aarhus and Copenhagen/Amager geothermal references. The inventory
also records whether each reference falls inside the horizon footprint and
whether its nearest 5 km column passes the CO2 screening rules. For example,
Thisted is retained but is currently shallower than the 800 m supercritical
CO2 threshold, so it is not selected by the CO2 deck generator. Inez is
outside the Area C horizon footprint and is retained as a reference marker.
Storage-area status and boundaries must be treated as screening information;
see the [Danish Energy Agency overview of CO2 storage licences and planning
areas](https://ens.dk/en/supply-and-consumption/licenses-exploration-and-storage-co2-including-environmental-consultation).

The generated artifacts are [`opm/data/regional-area-c-geological-grid.json`](opm/data/regional-area-c-geological-grid.json),
[`opm/build_regional_area_c.py`](opm/build_regional_area_c.py), and
[`opm/build_regional_deck.py`](opm/build_regional_deck.py).

## Scientific boundary

The expanded Gassum sensitivity experiment and parameter-comparison controls
are documented in [opm/SENSITIVITY_PROGRAM.md](opm/SENSITIVITY_PROGRAM.md).
Select **Gassum · expanded sensitivity** in the app to view joint LHS pressure
quantiles or individual low/reference/high parameter experiments, including
their simulated pressure dissipation after shut-in.

The **Area C · illustrative regional operations** option adds nine operating
scenarios from 12 completed OPM runs: Gassum CO2 injection, Thisted/Aarhus/
Copenhagen water doublets, and separate Stenlille dry-methane cycling. Select
the operating schedule and compare signed pressure effects against a matched
no-operation control or reference operation. Half-year steps expose seasonal
cycling. All rates, well placements and fluid assumptions are illustrative;
see [opm/REGIONAL_OPERATIONS.md](opm/REGIONAL_OPERATIONS.md).

The included deck represents mapped regional structure and petrophysics, but it
is not a history-matched Gassum field model. Facies-scale architecture,
boundaries, vertical communication, PVT, relative permeability, faults,
stresses, pressure limits, well deliverability, and thermal coupling require
calibration before engineering or regulatory use. The published ensemble varies
porosity, permeability, gross thickness and shared fault transmissibility, but
it is not a comprehensive uncertainty study: relative-permeability and
capillary-pressure sensitivity, structural uncertainty, aquifer-strength
sensitivity, fault-specific properties, PVT uncertainty and coupled
geomechanics have not been evaluated.

