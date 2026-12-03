# AI layout generation fix (V4 complete/recovery)

Apply to the complete V4 project, with or without the earlier Ollama response fix. Stop the server; back up existing ai_assistant.py, test_ai_assistant.py and static/layout_workspace.{js,html}; unzip into project root. Start using `bash START_AI.command`. Hard-refresh the browser.

Interpret a brief, inspect the full effective proposal and unresolved requests, then select **Apply reviewed proposal & generate layouts** and confirm. This uses the existing validated Python generator. It checks that returned projects match the approved form and reports generated levels, bedrooms per level and strategy. A failed generation explicitly warns if the prior drawing remains visible. The conservative literal parser is not a general natural-language planner; review all proposed parameters. Facing remains metadata; specify surveyed drawing north for Vastu. Stilt parking, arbitrary polygon/courtyard planning and the additional luxury rooms are not implemented. No changes to layout_engine.py or the drawing schema.

Regression: 73 tests run, 72 passed, 1 skipped (IFC runtime unavailable). AI tests use mocked provider responses; actual Ollama and browser interaction must be checked locally. JS syntax checked with Node.
