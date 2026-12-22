# Alpha and geothermal operating controls

Start the app with its local OPM service from the repository root:

```powershell
python opm/serve_operating_scenarios.py --port 4177 --workers 8
```

Open http://127.0.0.1:4177/. OPM Flow and its Python bindings run in Ubuntu-24.04
WSL on Windows. The same service works natively in an OPM-enabled Linux Python.
It binds to loopback and accepts validated operating configurations through its
local API. Jobs run serially by configuration, with eight single-threaded Flow
cases at a time by default.

## Controls

The requested catalogue covers Alpha at 1, 2 and 3 Mt/year for 20, 25, 30, 35
and 40 years, each with all geothermal plants on or off (Beta/Zeta off).
Prepare missing combinations using `python3 opm/precompute_operating_catalog.py`
in Ubuntu WSL. It runs two configurations in parallel, twelve Flow cases each,
and reuses only hash-identical geothermal-only controls. Per-configuration and
shared-control locks prevent a concurrent browser request from duplicating runs.
Each configuration retains its own pressure realizations and quantiles.

Injection rates are targets under the existing 285 bar well-pressure ceiling.
Some realizations cannot sustain the requested rate, especially at 3 Mt/year.
The app therefore shows the recorded minimum/maximum Alpha total across the 60
LHS runs alongside the requested schedule. It does not replace curtailed OPM
results with rate-scaled pressures or claim that all targets were delivered.

- Alpha: on/off, 0.2–3 Mt/year in 0.1 steps, and 5/10/20/25/30/35/40 years injection.
- Beta and Zeta: existing independent on/off switches, at 1 Mt/year for 20 years.
- All geothermal plants: on/off together. On means the four existing doublets
  circulate 100 m3/hour for 20 years. Off means zero production and reinjection
  from the first timestep, not just hiding their map markers.

Changing Alpha's duration does not extend or shorten the other injectors or
geothermal plants. All simulations continue through year 60 after shut-in.
The rate and duration parameter entries are replaced by the direct operating
controls, so they cannot silently override the displayed schedule.

Choose the rate, duration and operating switches, then click **Apply operating
settings**. Edits are labelled pending until applied, so several changes can use
one ensemble run. Cached exports load immediately. A new combination starts a local OPM batch;
the UI shows progress while retaining the last successful configuration on the
map. A failed or unavailable configuration leaves
the previous data and controls intact and displays an explanation. No pressure
scaling, shifted-response approximation or multiplication of marginal quantiles
is used for these controls.

Each new configuration runs the same 60 LHS realizations and 29 paired/reference
cases. Four old rate/duration paired cases are omitted because those quantities
are now set explicitly for the whole ensemble. When geothermal plants operate,
matching gas-off controls determine CO2-induced pumping-electricity differences;
these controls retain the same 20-year doublet schedule. With plants off,
recorded water injection/production and pumping electricity are all zero.
Their markers and pumping CDF links are removed. Pressure caused by CO2 wells
can still travel through an inactive plant's location; the map does not force
those cells to zero.

New exports are written to `dist/data/operations/<configuration-key>.json`.
Raw restarts, logs, matching deck/grid hashes and resumable completion markers
are kept in ignored `opm/lhs-project-operating-v6/`. Default 1 Mt/year, 20-year,
all-geothermal-on configurations reuse the existing validated site ensembles.

The Node static preview and GitHub Pages can display cached combinations but
cannot launch OPM. Uncached combinations require this local service. To prepare
a configuration without the HTTP service, run inside Ubuntu WSL:

```bash
cd /mnt/d/python/pressure-space
python3 opm/operating_scenarios.py --rate 0.5 --years 10 --alpha 1 --geothermal 0 --mode 00 --workers 8
```

The new runner verifies actual gas injection for each enabled/disabled well,
zero geothermal circulation when off, balanced and scheduled water volumes
when on, finite restart fields, and the complete 60-case LHS before publishing
an export. Realizations retain the supplied geometry and property perturbations
from `lhs-project-connectivity-v4`; it does not rebuild or overwrite that source.
