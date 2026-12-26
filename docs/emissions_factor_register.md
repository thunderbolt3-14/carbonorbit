# Emissions Factor Register

**Decision (21 November 2026):** retain the emissions pathway as unquantified for this submission. No project factors are approved or entered, and no numerical CO₂e, PM, or avoided-emissions result is reported. The emissions configuration intentionally leaves factor values unset.

| Mode / vehicle | Factor | Geography and year | Unit | Boundary | Source | Status |
|---|---:|---|---|---|---|---|
| BMTC bus | — | Bengaluru / current fleet not established | — | — | — | Needs a source with fleet/fuel definition and operating boundary |
| Private mode | — | Bengaluru / representative mode not selected | — | — | — | Select two-wheeler/car/taxi mix and source before calculation |

## Entry requirements

Before entering a factor, record its original source URL, publication year, geography, vehicle and fuel, pollutant, unit, occupancy basis, and boundary (tailpipe, operational, or lifecycle). The bus and private-mode factors must have compatible units and boundaries. Convert units in a recorded calculation, not by silently mixing factors.

TERI's Delhi g CO2 per passenger-kilometre estimates are contextual examples, not BMTC factors. ITF's lifecycle results must not be mixed with tailpipe-only values. CSTEP national scenario reductions are not emission factors and do not establish that ETA information causes mode shift. If no comparable factors can be sourced, leave the emissions calculator operational but do not report a numerical carbonOrbit scenario.

The scenario calculator requires factors and source descriptions in its request; it does not fall back to fabricated defaults. This closes the current evaluation's decision gate without asserting that emissions calculations or benefits were measured. Reopen the gate only when compatible, traceable factors and explicit activity/diversion inputs are approved.

**24 December 2026 update:** the calculation interface is complete in the API (`POST /api/v1/emissions/scenario`) and in the dashboard **Emissions scenario** panel. The panel requires the user to enter both factors, the shared boundary, the bus service case, and both factor sources, then shows the calculation with its assumptions. It does not prefill factors because none are approved. No numerical carbonOrbit emissions result is reported.
