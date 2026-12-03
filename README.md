> V4 update: see **V4_SETUP.md** for the integrated calculation assistant, optional authenticated Ollama access and pilot hosting instructions. Older V3 AI restrictions below describe the previous release.

# Secure Residential Layout Studio — minor project

This release adds authenticated private project storage in MySQL and basic customer/site metadata while preserving the existing geometry engine, suite planning, model weights, SVG format and 3D viewer. It does **not** implement the proposed compact-plot/tower redesign, live regulation engine or professional accuracy certification. See [MYSQL_SETUP.md](MYSQL_SETUP.md) for native database setup and [SECURITY.md](SECURITY.md) for threat model and test scope.

This is a complete standalone continuation of `gurgaon_layout_update`, not a replacement website or a dependency on an external GitHub project. It keeps the existing rectangular two-wing geometry pipeline, shared-wall construction, floor-plan SVG style, editor, API paths, viewer, DXF/GLB export and private account-backed drafts (in this release). The room programme and geometric partition rules now generate actual private suites and different level programmes. Base drawing CSS and viewer JavaScript are unchanged; the existing category selector and input validation have been extended.

## Compact planning changes

The prior standalone generator is retained; API paths, canonical geometry schema, 2D rendering conventions and exports are unchanged. The category selector and its input validation include the new categories. Compact planning now bounds room lengths, reduces the suite wet/dress band to a nominal 2 m, replaces the full-frontage hall with a smaller foyer for single homes without a core, shortens circulation to the last modeled door, and removes the duplicate upper lounge. Full room labels remain in the inspector; suite labels in the drawing are abbreviated. Bathrooms, dressing rooms, direct glazed balcony access and no shared bedroom walls are preserved in tested examples. The existing room-order ranker is unchanged; the secondary ranker is refitted on 146 valid synthetic plans with the same heuristic labels.

Example comparison (same 25 × 28 m plot, 4 bedrooms, selected valid alternatives from both releases): single-floor modeled circulation 44.2 → 23.3 m²; total nominal modeled space 265.6 → 207.4 m² including balconies. These are polygon sums, not certified carpet, built-up or FAR area. The compact footprint can leave unprogrammed recesses inside the site planning envelope. Different wing lengths across floors require structural/vertical-support review. No stairs, structure, waterproofing, fire or regulatory certification is implied. This is still a rectangular-wing concept engine, not a free-form architectural optimizer.

## Independent floors and apartment blocks

- Independent / builder floor: one separately identified residence per level, up to six levels. Upper levels enter through the common stair/lift lobby, not exterior doors. No internal stairs connect private apartments.
- Full-floor luxury apartment: same private floor access, with a wider nominal residence envelope (13.8 m rather than 11.8 m before variation and site constraints). One residence per level.
- Apartment building: one to four homes per level, each with its own entrance from a shared arrival lobby. The common vertical core is positioned between the banks of units where multiple units fit, with conceptual open-air gaps. Auto includes lift on multi-level residential blocks, and a service shaft. Shared stairs, lift, shaft, kitchen, utility and bathroom footprints align across floors; actual plumbing and mechanical routing are not modeled. Upper floors are connected in the schematic model through the stair allowance, not an engineered stair.
- Each residence retains the prior compact suite geometry, private ensuite, dressing space, directly accessible balcony, living/dining, kitchen, utility and guest powder room. All units have the same bedroom count in a project. Unit ownership, unique entrance, access graph, separate complete programmes and wet-room stacking are checked explicitly.

Five actual furnished examples for these categories are provided in `examples/`, with upper-floor SVG/PNG and full-project JSON. Plot examples: 25 × 28 m builder/full-floor, 35 × 28 m two-home floor, 50 × 28 m three-home floor, 65 × 28 m four-home floor. These are test inputs, not minimum plot dimensions or legal allowances. This is still a low-/mid-rise schematic rectangular wing engine, not a complete high-rise tower planner. Large open courts and long shared galleries may remain. No stilt/parking floor, independent fire stairs, mixed BHK sizes on one storey, service riser network, or regulatory certification is included. The existing synthetic preference models are unchanged; new independent-home constraints are deterministic, not new training on real developer plans.

## Run in VS Code without login or MySQL (local demonstration)

Open this folder in VS Code and run `python3 -m pip install -r requirements.txt` once, then `python3 run_demo.py`. Open http://127.0.0.1:8000. The design workspace opens directly, with no registration or sign-in. The launcher only listens on loopback. A private guest session is generated automatically per browser cookie; different browser profiles have separate projects. The same browser profile shares its session across tabs. Projects and sessions are held in memory and disappear when the process stops, the session expires, or the cookie is lost. Export JSON to retain a project. This is not a public multi-user deployment or an authenticated identity system. The geometry engine is unchanged.

## Run on macOS with native MySQL and account login

Extract the ZIP into Downloads. Stop any old Uvicorn process with Control+C. In Terminal or VS Code:

```bash
cd ~/Downloads/secure_residential_mysql && bash START.command
```

Open http://127.0.0.1:8000 and create an account. Install and start native MySQL Community Server first (see MYSQL_SETUP.md). On first run the launcher provisions a restricted application account using an administrator credential entered interactively, or uses your existing `.env`. It installs Python dependencies into a virtual environment. Python 3.11+ recommended. No external `architect` package or Gemini key needed. Read SECURITY.md for full setup, testing and limitations.

## Generate

Select a category; duplex/townhouse automatically set 2 floors, triplex 3, simplex 1. Default plot 25 x 28 m accommodates the examples. Enter 1–4 bedrooms per home, and generate. Apartment and mixed-use residential floors have the specified count per independent unit. For multi-level villa, duplex, townhouse, triplex and penthouse the bedroom count means the total across the connected residence. Penthouse supports 1–3 levels as a standalone concept (not a complete tower). Apartment blocks may need substantially wider plots; if infeasible, a 422 response explains the spatial constraint rather than silently dropping a bathroom or balcony.

A 4-bedroom duplex has one entry-level guest suite, living/dining, kitchen, powder and utility, with three upstairs bedrooms including master and one shared family lounge. Triplex adds a third level of lounge, terrace, powder and storage; fewer bedrooms can be allocated differently. All stair cores align vertically; upper private levels use stair-lobby access rather than modeled exterior entrance doors. A single-level residence has one dedicated ensuite, dressing area and 1.5 m nominal-depth balcony with sliding glazed access for every bedroom. Each suite is separated by bathroom/dress buffer bands; bathroom and dress doors connect exclusively to its bedroom, with no bedroom-through-bedroom access. A 700 mm nominal direct bedroom-to-balcony path is checked for furniture obstruction. This is not a wheelchair compliance check.

## Review and exports

Switch between levels using existing toolbar. Use Technical or Furnished display, zoom/pan, view schedules, edit JSON or supported element fields, validate, export SVG/PNG/DXF/JSON/CSV, and inspect the 3D / 360 view or export GLB. Rail walls have a nominal 1200 mm height and are represented in 3D. Glazed sliding door is stored as a canonical door with `glazed` and `sliding` metadata. Saved old projects without the new `suite_policy` marker retain legacy validation; generate a new layout to obtain private suites. Legacy browser-local drafts are not loaded; export them in the old application before upgrading if you want to retain them.

## Model

`planning_model.json`: existing ridge-regression ranker trained on 736 synthetic room sequences. `suite_quality_model.json`: additional ridge-regression ranker refitted on 146 synthetic generated valid floor plans, with six geometry metrics and explicitly defined heuristic preference labels. Not a neural network trained on developer floor plan images, not expert annotations, not a prediction of architectural approval. Retrain with `python suite_quality.py` (and `python planning_preferences.py` for the original ranker). Mandatory suite checks do not depend on learned weights.

## Testing

`python -m pip install -r requirements-test.txt` then `python -m unittest test_smoke test_preferences test_luxury_suites test_compact test_residential -v`.
See TEST_RESULTS.txt (28 passing tests), examples/ and REFERENCE_NOTES.md. Backend tests exercise the real geometry, SVG, DXF, GLB and mesh endpoints, missing door/glazing detection, blocked furniture route, stair alignment, categories and count allocation. JS/Python and shell syntax checked. Browser and macOS execution have not been verified end-to-end in this environment.

## Architectural limitations

Concept-level only. The retained rectangular corridor topology is not a complete high-rise apartment designer: no irregular tower footprints, double-height voids, structural grid, detailed stairs or actual stair 3D assembly, wet-service shaft routing and vertical plumbing coordination, fire egress/pressurization, facade engineering, accessible turning/clearance certification, solar analysis, or code-compliant setbacks/FAR. Bathrooms use schematic mechanical ventilation assumptions that need MEP design. Balcony width and rails are nominal and not legal design minima. Some nominal rooms or corridors may remain oversized due to fixed wing topology; alternate ranking is a proxy, not professional certification. Apartment side gaps are open-air conceptual allowances, not approved light courts. The penthouse label is a residential unit concept, not proof it sits atop a modeled tower. The actual floor plan must be reviewed by a licensed architect before construction or regulatory use.

## Vastu directional audit (new)
Generate a plan, then choose **Vastu audit** in the right-hand Design inspector. Set north relative to the top of the drawing (0° = top, 90° = right), or enter a custom clockwise surveyed angle. Select all residential levels or the current floor, then click Apply north & run audit. The direction is saved in the project JSON. Export the room-wise results as CSV. No extra dependencies, MySQL or Docker are required for the local `python3 run_demo.py` mode.

The audit checks selected traditional directional preferences for kitchens, bedrooms, living/dining, bathrooms, stairs, modeled entrance positions, modeled puja rooms and selected functions in the central zone. Apartments use residence-specific bounding boxes and a common-area check. The simplified eight-sector profile scores preferred=1, alternative=0.5, review=0 with equal weighting; it is not a universal Vastu standard or certification. No orientation is assumed; missing elements are not fabricated. It neither automatically rearranges geometry nor evaluates unmodeled water tanks, door-facing padas, furniture-facing or planetary/religious outcomes. Actual survey north, structural design and regulations must be verified separately.

This release's Vastu module was added after the academic PDFs in documentation/ were created; those PDFs describe the earlier implementation and are not updated by this code release.
