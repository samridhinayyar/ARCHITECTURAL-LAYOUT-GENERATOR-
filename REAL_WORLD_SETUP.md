# Real-world Python BIM upgrade (concept-stage)

This release extends the previous free Python BIM project; no Autodesk account, paid API, Docker or C# is required. Existing SVG/DXF/GLB/JSON, Vastu, IFC, quantity and MySQL paths remain. IFC runtime validation remains pending.

## Run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-bim.txt -r requirements-test.txt
python -m unittest discover -v
python run_demo.py
```
Open http://127.0.0.1:8000. Use the existing UI, choose Builder floor, dimensions 45 × 60 ft, 4 floors, one unit/floor, 3 bedrooms, five alternatives, 800 mm concept margin, open parking 0, stairs/lift Auto or Include, and Compact corner core (or Auto). The five variants differ in wing allocation and room depth. No stilt floor or additional amenities are implied. This uses nominal room centreline dimensions and a compact 3.2 × 3.9 m stair reservation, not designed stairs or compliant clear widths.

New buttons export Property review JSON, a centre-cut section SVG, and a front massing silhouette SVG. Existing plan presentation stays unchanged.

## API calls

Use the existing authenticated FastAPI API, with the session cookie and X-CSRF-Token from `/api/auth/session`. These are local POST endpoints accepting `{"project": <existing project JSON>}`. Do not bypass security or expose demo publicly.

- `/api/v4/real-world/review`: optional `profile` object with `authority`, `source_url`, `effective_date`, `road_width_mm` (provenance only), `max_nominal_far`, `max_envelope_coverage_percent`, `max_modeled_height_m`, `minimum_open_parking`, `setbacks_mm` (left/front/right/rear). These are supplied *screening* limits, not verified applicable law. Nominal area proxies are not regulatory FAR or RERA carpet area. Status is always requires_authority_review.
- Optional `finance` object: `saleable_area_m2`, `sale_rate_inr_m2`, `land_cost_inr`, `construction_cost_inr`, `other_cost_inr`. All explicit inputs; no market prices inferred. Example: 100, 100000, 2000000, 4000000, 1000000 respectively. Profit ₹3m; simple ROI 42.8571%, not IRR.
- `/api/v4/export/section`: optional `axis` (`x`/`y`) and `cut_mm` in model coordinates. Diagram of intersected room volumes, not detailed structural section.
- `/api/v4/export/elevation`: optional `side` (`front`, `rear`, `left`, `right`). Orthographic silhouette; not facade design or hidden-line drawing.

## Full requested scope / honest status

1. Linear and multi-unit central core: existing rectangular planner, not generalized solver. Compact corner core: added for one 3 BHK shared residential unit/floor with stairs and lift; fixed typology, not CP-SAT. Irregular/L-shaped footprint, courtyard and stilt generation remain unimplemented. Existing 'irregular' label clarified as rectangular wing variations.
2. Regulatory screening: user-supplied limits with sources and unknown status. Official starting points: Haryana municipal https://obpas.ulbharyana.gov.in/ ; HSVP https://obpas.hsvphry.org.in/ ; Delhi https://dda.gov.in/building-laws ; Rajasthan https://www.udh.rajasthan.gov.in/content/raj/udh/udh-department/en/building-bye-laws0.html . No legal thresholds copied or assumed. Need plot-specific rules and current amendments.
3. Documentation: existing technical drawings plus schematic room-volume sections and envelope elevations. Construction-ready sections/facades/dimensioned packages remain pending.
4. Structural: core allowances only, not structural grid, foundations, reinforcement, loads or OpenSees analysis.
5. MEP: wet-zone stacking review only. No routed pipes, wiring, HVAC or clash engine.
6. Environment: glazed opening / room floor area proxy; not daylight, wind, solar or energy simulation.
7. Finance: scenario calculator with supplied saleable area, prices and costs, plus existing partial quantity/cost API. Regional price database, verified area definitions, IRR and full BOQ remain pending.

## Acceptance and benchmark

`benchmarks/` contains the actual generated reduced-scope Gurugram sample and its outputs. Full customer brief includes attached baths, dressings, balconies, lift, stilt parking, servant room, private terrace, puja room, office, pool, family lounge and Vastu preferences. Only the suite/core requirements are covered in this release. The full brief is not a passed benchmark. No assumption of statutory approval. Five accepted variants passed the same existing audit, not independent architect review. Parking test demonstrates refusal rather than omission. For future development use independently reviewed feasible briefs, reference drawings and verified rules; separately measure success on feasible cases and incorrect acceptance of invalid cases.
