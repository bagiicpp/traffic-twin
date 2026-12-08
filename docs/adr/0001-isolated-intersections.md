# 1. Three separate intersections instead of one corridor

Date: 2026-12-08 · Status: accepted

## Context

The first simulation modelled one corridor of four connected intersections (FD104–FD107) on three days. All four sit on the same two streets and look alike, so the replay mostly showed one kind of junction. It was also hard to say which signal caused a difference between modes, because each mode changed all four signals at once.

## Decision

Simulate three intersections chosen to differ in geometry and size, each with a small surrounding network (about 200 m radius):

- FD106 Pilatusstrasse–Obergrundstrasse: a large crossing of two main roads (8 approaches)
- FD104 Pilatusstrasse–Hirschmattstrasse: an ordinary four-arm crossing
- FD203 Alpenstrasse–Stadthofstrasse: a small two-approach junction near the lake

Every intersection runs on the same three days, which gives 9 scenarios. In every mode, only the centre signal changes. Neighbouring signals keep their fixed-time plan, so any difference between modes comes from the centre alone.

The old OSM file only covered the corridor, so the road map for each intersection is downloaded once from the Overpass API and committed under `simulation/osm/`. That keeps builds reproducible offline. Map data © OpenStreetMap contributors (ODbL).

## Alternatives considered

- **A station hub (FD100 Bahnhofplatz, then FD202 Schweizerhofquai) and a bridge crossing (FD117).** The first plan was FD100 / FD117 / FD116. FD117, FD110 and FD115 have no ML forecasts at their centre signal, so ml mode would be identical to cameras there. FD100, FD202, FD116, FD111, FD109 and FD211 gridlock on the OSM-guessed network even at 30–45 % of measured demand. Several network fixes were tried on FD100 and did not help: per-approach phases, dropping turn-lane tags, keeping only routes through the centre, and direction-aware detector matching. Of the 14 intersections with forecasts, only FD106, FD104 and FD203 run cleanly with forecasts on at least two phases.
- **Keep the corridor and add days.** Rejected: the intersections all look alike, and the effect of each signal stays mixed with the others.
- **Choose only from intersections the old OSM file covered** (FD100, FD103–FD107, FD115). Rejected: they are all close to the station and less varied, and the small ones are mid-block crossings on the old corridor.
- **Fully isolated junctions with no neighbours.** Rejected: the user wanted queues to be visible as they spill back toward the next junction.

## Consequences

- There are 3× as many scenarios, so builds and simulation runs take about 3× as long.
- The demand scale is calibrated separately for each intersection, because one network jams at a different load than another.
- FD104 and FD106 are about 150 m apart, so their surrounding networks overlap.
- The ML mode only changes the maximum green time. At FD104 both phases take their critical approach from the same road, so the plan is always 50/50, and at FD203 the greens end early (gap out) before reaching the maximum. At both, ml gives the same result as cameras. Only at FD106 does the plan differ, and even there the effect is within the run-to-run noise.
