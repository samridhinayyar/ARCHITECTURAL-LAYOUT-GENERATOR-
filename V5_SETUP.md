# Architectural AI Studio V5 — amenities and saved conversations

## Upgrade
Based on V4 COMPLETE plus the preceding Ollama layout-generation fix. The modified-files archive contains the cumulative latest AI fix and V5 changes. Use it only with that complete V4 project. The full V5 archive is safer for older/mixed installations. Back up your project first. Stop the server before replacing files. On Mac, in the project directory:

    unzip -o "$HOME/Downloads/architectural_v5_modified_codes.zip" -d .
    source .venv/bin/activate
    export ARCH_AI_PROVIDER=ollama
    export OLLAMA_MODEL=qwen2.5:7b
    python run_demo.py

For a fresh complete installation extract to a new folder and run `bash START_AI.command`. Open http://127.0.0.1:8000 and hard-refresh. No additional Python dependency for this upgrade.

## New features
Set Include for the new property feature flags, or explicitly request them in the assistant. Home office, puja room, separate family lounge, servant room with a directly connected ensuite, and a private top-level terrace are generated with existing rectangular wing modules. Independent residences receive the requested indoor amenities per residence; multi-level single homes receive them on the entry floor. The terrace is top residential level only; lower independent floors receive an enclosed flex room at that footprint. A swimming pool flag reserves a nominal 5 x 3 m outdoor site rectangle, not an engineered swimming pool. All remain schematic. If the required programme is too large, generation fails instead of silently dropping required amenities. Stilt/basement parking, full irregular/courtyard plans and engineering are still unsupported. No construction or regulatory certification.

Test prompt: Design a 3 BHK builder floor on a 22 x 35 m plot with four residential floors, one residence per floor, required lift and stairs. Include a home office, puja room, separate family lounge, servant suite, private terrace and swimming pool. Use compact corner-core planning, generate five alternatives. Review the form then apply and generate. Pool is a schematic allowance; choose zero open parking for this benchmark.

The 45 x 60 ft plot with every new amenity cannot fit using this engine, and is explicitly rejected. It can still generate the original reduced 3 BHK benchmark without requiring all added rooms.

## History
Expand Saved chat history under Architectural AI assistant. Successful Ask AI and Interpret with AI exchanges are saved automatically, up to 50 pairs (4,000 characters per turn); the last six turns are used as recent context on reload. Applying/generating a plan no longer clears the recent context. Opening/importing a different project resets active context without deleting archived messages. History is account-wide (not separate named chats per project). Download chat history exports the visible archive as JSON; Delete saved chat history removes stored turns after confirmation. Unapplied structured proposals, failed requests and calculation reports are not archived as chat turns. Use the existing report export for exact calculations.

Local demo: history persists in the same browser's local storage across reloads and server restarts. Private browsing/clearing browser data may erase it. Anyone sharing that browser profile can read local demo history; use account mode for different users. Local demo projects themselves are still temporary.

Authenticated mode: `bash START_AI_ACCOUNT.command` with configured native MySQL; the startup schema creates the new chat_exchanges table. No browser-wide chat storage is used for authenticated accounts. All history queries and deletions are scoped to the logged-in owner; existing session, CSRF and AI rate limits apply. Production security/hosting and MySQL live testing remain necessary. Back up the database before upgrading. Ollama remains private to the server.

## Verification
79 automated tests ran: 78 passed, one skipped (IfcOpenShell absent). Six new tests cover amenity generation, required amenity audits, small-plot rejection, explicit AI flags, persisted database history/quota and authenticated cross-user isolation/deletion/CSRF. Model responses are mocked; live Ollama, macOS browser interactions, native MySQL and IFC runtime not verified. JS syntax checked with Node. This is an extension of the existing conceptual generator, not a general optimizer or a verified architectural design.
