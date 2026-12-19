# PressureSpace Gassum model assumptions

This document records the inputs used for the published Gassum OPM Flow
screening ensemble. The model is reproducible, but it is not history matched or
calibrated for engineering design, induced-seismicity assessment, operational
approval or permitting.

> **Proof-of-concept disclaimer:** this model demonstrates an interactive
> visualization and scenario-screening workflow. It does not quantify validated
> available pressure space. The interface pressure constraint is a
> user-configured illustrative threshold, and the ensemble is not a comprehensive
> uncertainty study. Outputs are not storage-capacity estimates, safe injection
> envelopes, forecasts, or evidence for engineering or regulatory decisions.

## Geological grid

- OPM Flow 2026.04 in `CO2STORE` mode with CO2 and H2O components.
- The 46 × 49 × 6 grid has 2 km cells, 2,032 active columns and 12,192 active cells.
- `opm/rebuild_buffer_grids.py` samples the nearest common XY position for
  Area C iter-2 Gassum and Vinding within 2 km. Fjerritslev is sampled
  independently. For 244 columns without an iter-2 seal pick within 1 km,
  the original Area C seal supplies local control. 222 of these are active.
- South of Randers the original Area C gross interval replaces iter-2
  thickness in 81 connected thin columns. The original thickness weight tapers
  smoothly to zero over 6 km across 104 additional columns. Top and seal
  depths stay fixed. All 81 core columns transmit flow.
- Eight well locations constrain top and base with a 4 km taper, extended to
  8 km at Hobro-1. The input column there has a 2,344 m TVDSS top and 145 m
  gross thickness. Shared OPM corner nodes average neighbouring columns.
- Eight cells within 8 km of Hobro-1 exceeded 250 m gross thickness. Linear
  interpolation of surrounding top and thickness precedes the well tie.
  The former 97-column gap northeast of the well uses iter-2 paired picks.
- Where the horizons cross at Thorning, 13 connected columns use interpolated
  thickness. The injector assumes about 70 m. This is a hypothetical interval
  and a real pinchout remains possible.
- All positive, permeable Gassum intervals with valid geometry are active.
  Non-positive intervals are omitted from the viewer. The northern edge
  reaches 885 m gross thickness and requires further geological review.
- The Karlebo proxy uses the relative position of iter-2 TS-15 between
  Fjerritslev and Gassum and Gassum property trends at its own midpoint.
  It has no separate flow simulation.

## Containment risk screening

The mapped interval from top Fjerritslev to top Gassum is a geometric proxy.
It does not measure continuous sealing shale or predict leakage. The model
retains a no-flow upper boundary. Pressure and CO₂ can move laterally through
connected cells, including those excluded from well placement.

A CO₂ completion requires a top at least 800 m deep, at least 20 m gross
reservoir and at least 20 m separation with local iter-2 seal control.
Crossed or absent intervals and thin positive intervals are flagged first.
The fallback class marks remaining intervals using the original Area C seal.
The map uses base geometry. Each deck also checks its perturbed thickness.
The 3D surface uses the highest caution category among each face's corners.
Passing these illustrative thresholds does not establish containment.

## Rock and fluid inputs

- Spatial porosity: approximately 0.120–0.300 in active cells.
- Spatial horizontal permeability: approximately 14–1,670 mD in active cells.
- Uniform net-to-gross of 0.72.
- Vertical permeability: 5.48% of local horizontal permeability in the reference case.
- Rock compressibility: 4×10^-5 bar^-1 at a 200 bar reference pressure.
- Initial pressure: 180 bar at the 1,800 m datum, initialized hydrostatically.
- OPM uses a uniform 60 °C in the reference case. The sensitivity range is 40–80 °C.
- Relative-permeability and capillary-pressure tables are included verbatim in
  the downloadable reference deck.

### Gassum petrophysical calibration

The OPM cells represent the sand-rich reservoir fraction, so the calibration
uses supplied LAS samples within the Top Gassum–Top Vinding interval for which
`Vshale <= 0.40`. It does not use the median of the complete sand-plus-shale
interval. Five wells provide sand porosity medians: Gassum-1 (0.265 at 1,525 m
mid-reservoir TVDSS), Hobro-1 (0.201 at 2,416 m), Hyllebjerg-1 (0.170 at
2,639 m), Kvols-1 (0.195 at 2,459 m), and Voldum-1 (0.107 at 1,786 m).

A robust Theil-Sen trend limits the leverage of the anomalously low Voldum-1
value while retaining it in the evidence:

`porosity = 0.38608518 - 0.0000796026 × mid-reservoir depth (m TVDSS)`

Values are constrained to 0.12–0.30 outside the calibration support. Each grid
column uses its mapped mid-reservoir depth, calculated halfway between Top
Gassum and Top Vinding. Horizontal permeability is then calculated from 1,072
paired sand-sample PHIE and supplied `PERM_GEUS` observations:

`permeability (mD) = 10 ^ (-0.24105203 + 11.54564195 × porosity)`

`PERM_GEUS` is log-derived rather than a new core calibration. The trend is
therefore more representative of the supplied sand observations but still does
not resolve local facies or diagenetic variation. The complete observations,
fit diagnostics and limits are in
`opm/data/gassum-petrophysics-calibration.json`.

## Boundary conditions

The lateral pore volume multiplier ranges from 1 to 1,000,000 with a reference of 1,000. Corners receive one multiplier. The model top and base are no-flow boundaries.

## Geological uncertainty ensemble

The 60 joint cases vary rock, fluid, boundary and operating parameters. Thickness uncertainty is 15% with a 10 m minimum.

The P10/P50/P90 selector also changes the geological property maps. Porosity
shows the 0.9/1.0/1.1 multiplier levels, permeability shows the
0.4966/1.0/2.0138 levels, and gross thickness shows -1/0/+1 mapped standard
deviation. Every property uses one fixed colour scale spanning its displayed
P10–P90 range, so changes in colour represent actual changes in value rather
than legend rescaling. Top depth remains fixed because structural uncertainty
is not included.

Property maps show marginal inputs. Pressure maps show cell-wise quantiles of layer averages over the 60 joint runs.

## Fault representation

All 29 supplied map traces are rasterized onto Cartesian `MULTX` and `MULTY`
faces and extended vertically through all six layers. Every fault uses the same
state in a scenario:

| State | Transmissibility multiplier |
| --- | ---: |
| Open | 1.0 |
| Semi-open | 0.05 |
| Closed | 0.0001 |

These are scenario multipliers, not measured fault transmissibilities.

## Wells and schedule

| Project | OPM cell | Browser reference |
| --- | --- | --- |
| Gassum | I=28, J=31 | CO₂ |
| Thorning | I=10, J=15 | CO₂ on interpolated thickness |
| Voldum | I=36, J=20 | CO₂ |
| Skejby | I=33 and 34, J=11 | Production and reinjection |
| Randers | I=28 and 29, J=26 | Hypothetical doublet |
| Viborg | I=9 and 10, J=25 | Hypothetical doublet |
| Silkeborg | I=14 and 15, J=9 | Hypothetical doublet |

- Wells are completed in all six layers.
- Maximum bottom-hole pressure: 285 bar.
- Unit-response rate: 1 Mt CO2/year.
- Rate conversion assumes 1.87 kg/Sm3, giving 1,464,091 Sm3/day per Mt/year.
- Simulation begins 1 January 2027. Injection durations span 10–30 years.
  Published response years are 1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50,
  55 and 60.
- The browser linearly interpolates between published OPM response years.

## Ensemble and browser calculations

Four configurations independently simulate the 60 joint LHS draws and 33
reference or paired cases. Alpha operates in each. Beta and Zeta each
inject 1 Mt/year when enabled and zero when shut. Pressure at a shut well
can reflect the other wells. The default configuration uses Alpha alone.

Each simulation includes all four doublets at 2,400 m³/day per plant,
with a producer near the marker and a reinjector one cell east. These
are screening placements. Another 93 matched cases shut all gas wells.
The popup subtracts each plant's water-only pumping estimate from its
combined estimate. Energy in kWh is the sum of water volumes in m³ times
injector minus producer bottom-hole pressure in bar divided by 36 and
70% efficiency. This omits surface losses and thermal feedback. The
60-run empirical CDF is sorted independently for each plant and setting.

## Important exclusions

The current model does not contain history matching, calibrated aquifer
support, facies-scale layering, coupled geomechanics, stress-dependent fault
behaviour, induced-seismicity probability, well injectivity calibration or
permit-ready operating limits. The pressure constraint selected in the
interface is a screening threshold, not a calibrated fracture-pressure or
fault-reactivation limit.

Structural uncertainty and fault-specific properties remain untested.

See `data/model-manifest.json`, `model/GASSUM_REFERENCE.DATA`, and the source
under `opm/` for complete reproduction details.
