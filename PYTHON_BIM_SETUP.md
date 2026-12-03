# Free Python BIM upgrade

No Autodesk account, external API key, cloud upload, C# or Docker. The existing HTML/JS browser interface is retained; BIM calculations and API endpoints are Python. Existing layout engine and Vastu code are unchanged.

## Install on your Mac
Use a clean feature branch from the original repository (not the previous Autodesk/C# patch).

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -r requirements-bim.txt
python -m unittest test_python_bim -v
python run_demo.py
```

Open http://127.0.0.1:8000. Generate or open a plan. Click IFC or Quantities CSV. The quantity endpoints work even if optional IfcOpenShell cannot be installed. If IFC installation fails, try a supported Python version (e.g. Python 3.12), checking package wheel availability for your Mac. Keep the server bound to loopback. Optional MySQL account mode remains unchanged.

## API routes (existing session and CSRF required)
All routes below are POST with JSON body `{"project": <existing layout JSON>}`. For the estimate add `"rates": {"door_count": 10000, "wall_net_volume_m3": 4500}`. These are example rates only, not market data. No cloud calls are made.

- `/api/v4/export/ifc` — IFC4 schematic model, optional IfcOpenShell.
- `/api/v4/bim/quantities` — JSON quantity report.
- `/api/v4/export/quantities` — CSV quantity report.
- `/api/v4/bim/estimate` — partial INR estimate using user-supplied rates; no pricing database.

Use the existing browser session and `api` helper in static/layout_workspace.js. Do not bypass CSRF or authentication. The estimate endpoint is not connected to a UI in this release. Supported rate keys: modeled_space_area_m2, wall_net_volume_m3, door_count, window_count. Avoid double counting when rates overlap.

## Limitations and tests
Existing project audit is required before exports. Quantity reports are schematic: wall junction overlaps are not deducted; railings excluded from wall volumes; modeled room areas include all space polygons, not regulatory or saleable area. IFC includes schematic walls, openings, spaces and furniture, not engineered structures or native RVT. Use a BIM viewer to check geometry. The optional IFC dependency was unavailable in the preparation environment; IFC round-trip test must pass locally before release. No claim of construction readiness or regulatory certification. No new MEP, slab or structural design implementation. Check the original repository version before applying the patch. Do not commit .env or private models.
