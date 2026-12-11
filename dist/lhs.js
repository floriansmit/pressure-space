// LHS results are a fixed simulated schedule, with uncertainty pooled over all 60 cases.
const lhsReady = fetch('data/lhs-pressure.json?v=1', {cache:'no-store'}).then(response => {
  if (!response.ok) throw new Error('LHS pressure dataset unavailable');
  return response.json();
});
const originalPopulateReservoirs = populateReservoirs;
populateReservoirs = async function () {
  try {
    const reservoir = await lhsReady;
    if (!state.model.reservoirs.some(r => r.id === reservoir.id)) state.model.reservoirs.push(reservoir);
    originalPopulateReservoirs();
    els.reservoir.value = reservoir.id;
    selectReservoir(reservoir.id);
  } catch (error) {
    originalPopulateReservoirs();
    $('engineLabel').textContent = error.message;
  }
};
const originalPressureAt = pressureAt;
pressureAt = function (point, year = state.year) {
  if (!state.reservoir?.is_lhs) return originalPressureAt(point, year);
  return seriesValue(point.pressure_bar, year, {10:0,50:1,90:2}[state.percentile]);
};
const originalSelectReservoir = selectReservoir;
selectReservoir = function (id) {
  const lhs = state.model.reservoirs.find(r => r.id === id)?.is_lhs;
  if (lhs) {
    state.rate = 1; state.duration = 20;
    state.betaEnabled = false; state.zetaEnabled = false;
    if (state.section.enabled) toggleSection(false);
    if (['co2','geothermal'].includes(state.layer)) {
      state.layer = 'pressure';
      document.querySelectorAll('.layer-button').forEach(b => b.classList.toggle('active', b.dataset.layer === 'pressure'));
    }
    els.rate.value = '1'; els.duration.value = '2';
  }
  originalSelectReservoir(id);
  els.rate.disabled = Boolean(lhs); els.duration.disabled = Boolean(lhs);
  $('sectionToggle').disabled = Boolean(lhs) || !state.reservoir.is_opm_result;
  document.querySelectorAll('[data-layer="co2"], [data-layer="geothermal"]').forEach(b => b.disabled = Boolean(lhs));
};
const originalRender = render;
render = function () {
  originalRender();
  if (!state.reservoir?.is_lhs) return;
  $('engineLabel').textContent = 'OPM Flow · 60 LHS runs · 1 Mt/year · 20 years injection';
  $('faultCaption').textContent = 'LHS uncertainty includes open, semi-open and closed faults plus sampled aquifer support';
  $('legendCaption').textContent = `P${state.percentile} · LHS 60 runs · pressure change (bar)`;
  $('envelopeText').textContent = 'Cell-wise ascending P10/P50/P90 pressure changes across 60 runs. Each run uses its own initial pressure. Years 21–60 include simulated shut-in. Geological fields show the reference grid.';
};
// Also handle a fast initial model fetch completing before this script loads.
if (state.model) populateReservoirs();
