# Expanded sensitivity programme

The Gassum experiment contains 60 randomized LHS cases plus 35 paired cases
(reference, low/high parameter changes, two alternative fault states and a
CO2 dissolution toggle). All simulations span 60 years. The joint LHS uses a
fixed 1 Mt/year Alpha injector for 20 years followed by shut-in. Paired cases
change exactly one input at a time, including operational changes.

## Parameters and interpretation

The full numerical ranges and reference values are recorded in
`sensitivity_program.py` and the generated manifest. They cover permeability,
porosity, thickness, Kv/Kh, rock compressibility, boundary support, salinity,
temperature, irreducible water, gas relative-permeability endpoint, water and
gas Corey exponents, capillary pressure, injection rate and duration, Beta and
Zeta injection, fault state, and dissolution of CO2 in brine.

These are illustrative screening ranges, not measured Danish reservoir
probability distributions. LHS continuous inputs are sampled independently.
The dissolution toggle and operational scenarios are paired comparisons,
not dimensions of the 60-case joint ensemble. The joint ensemble uses
immiscible CO2/brine; `DISGASW` activates dissolution in the paired alternative.
Corey curves describe drainage, without hysteresis or residual-gas trapping.
Capillary pressure uses a monotonic quadratic gas-saturation curve rather than
an assumed calibrated entry-pressure model. Reservoir temperature changes the
CO2/brine PVT; it does not represent thermal transport.

Native `CO2STORE`, `GAS`, `WATER`, `SALINITY`, `RTEMP`, `WSF` and `GSF` are
used. Ignored compositional keywords are removed. Each edge cell receives its
pore-volume multiplier once, including corners. This differs from the earlier
ensemble's corner treatment, so changes between ensembles cannot be attributed
to sampling alone. Paired comparisons share the corrected formulation.

References: [OPM CO2STORE](https://opm.github.io/opm-flow-editor-support/keywords/CO2STORE.html),
[OPM SALINITY](https://opm.github.io/opm-flow-editor-support/keywords/SALINITY.html).
SALINITY values are mol NaCl/kg water; pressure and capillary pressure are bar.

## Reproduce in Ubuntu WSL

```bash
cd /mnt/d/python/pressure-space
python3 opm/sensitivity_program.py prepare
python3 opm/sensitivity_program.py add-dissolution
OMP_NUM_THREADS=2 python3 opm/sensitivity_program.py run --workers 3
python3 opm/process_sensitivity.py
```

Preparation requires a fresh directory; execution resumes cases with matching
successful deck hashes. Failures retain their logs and are retried on rerun.
Do not edit inputs while a batch runs. Export requires all cases completed,
unchanged hashes, finite restart pressures and positive recorded gas injection.
Positive injection does not establish achievement of the requested rate or
close a component mass balance. Each well retains a 285 bar BHP ceiling.

The export calculates changes relative to each run's own initial pressure,
averages six layers, and reports ascending cell-wise 10th/50th/90th percentiles
across the joint ensemble. It also exports deterministic paired curves.
Annual reporting is sampled at 13 displayed years through year 60. Quantiles
are not whole-field realizations. They describe the chosen screening ranges.

## App controls

Choose **Gassum · expanded sensitivity**, then select joint uncertainty or an
individual parameter and a setting. Paired maps and curves show actual
simulation outputs, with a dashed reference curve and a selected-cell pressure
dissipation metric. Percentile controls apply only to the joint LHS. The
original ensemble and initial 60-run LHS remain selectable.

## Regional operations

The user selected explicitly illustrative operating schedules. A separate
regional programme now implements CO2/geothermal pressure scenarios and dry
methane storage cycling; see [REGIONAL_OPERATIONS.md](REGIONAL_OPERATIONS.md).
Its 12 completed runs produce nine selectable operating scenarios and three
matched no-operation controls. These use stated screening assumptions rather
than the site histories discussed below.

The Area C static model and its existing run do not yet support a defensible
combined regional operational forecast. The current inventory misses Rødby,
uses approximate coordinates for several sites, excludes shallow geothermal
cells with a CO2 storage filter, and lacks coverage for some reference sites.
These require separate geological-domain and site-location verification.

Geothermal scenarios require doublet locations/completions, production and
reinjection schedules, and injection temperatures. A pressure-only water
doublet can be a screening scenario, but predicting cooling needs thermal
transport. Thisted should not be excluded merely because it fails a CO2 depth
criterion. Stenlille methane storage requires gas PVT/composition, initial gas
and cushion gas, completions and seasonal injection/withdrawal schedules.
A CO2 injector at Stenlille does not simulate natural-gas storage. CO2/methane
interaction requires an appropriate multicomponent fluid model.

Actual histories and a multicomponent/thermal model remain necessary for a
calibrated combined operational forecast. The illustrative regional results
are separate from the Gassum Alpha/Beta/Zeta paired experiments above.
