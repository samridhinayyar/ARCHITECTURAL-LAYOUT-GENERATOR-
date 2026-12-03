> V4 update: see **V4_SETUP.md** for the integrated calculation assistant, optional authenticated Ollama access and pilot hosting instructions. Older V3 AI restrictions below describe the previous release.

# Optional architectural AI assistant

Based on Architectural Real World V2. Python remains responsible for geometry and validation. No change to layout engine, BIM, Vastu, database, or drawing format. Existing offline brief parser remains available.

## Free local mode (recommended)
1. Install Ollama from https://ollama.com/download/mac (see https://docs.ollama.com/macos; macOS 14+). Launch it. In a terminal run `ollama pull qwen2.5:7b` (about 4.7 GB). If memory is limited try `qwen2.5:1.5b` and change the model setting below; smaller models may be less accurate. Keep the local Ollama service running; if not running use `ollama serve` in a separate terminal. Keep the service bound to loopback. Use a downloaded local model, not a cloud model.
2. Append to your project-root `.env` (do not overwrite MySQL settings):
```
ARCH_AI_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:7b
```
3. Activate the project's venv; install `python -m pip install -r requirements.txt -r requirements-bim.txt`. Run `python -m unittest test_ai_assistant -v`, then `python run_demo.py` and visit http://127.0.0.1:8000.
4. In the Requirements sidebar open Architectural AI assistant. Ask a question or Interpret with AI, review the proposed changes and unresolved requirements, then click Apply reviewed proposal. Generate layouts separately. Do not assume missing requirements were met. Clear chat resets browser-memory history. No chat is saved by this integration.

## Optional official OpenAI API
API billing is separate from ChatGPT: https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform. Create an API key at https://platform.openai.com/api-keys; configure billing and usage controls before enabling. Keep `.env` private. Replace the provider configuration above with:
```
ARCH_AI_PROVIDER=openai
OPENAI_MODEL=gpt-4o-mini
OPENAI_API_KEY=YOUR_KEY
```
Restart. Check cloud consent in the UI before each session of use; messages, recent history and current form fields are sent to OpenAI. The code sets store=false but this is not a promise of zero retention. No cloud calls when using local mode. No API key is sent to the browser. To disable, set ARCH_AI_PROVIDER=disabled and restart.

## Scope / testing
New API is deliberately restricted to loopback guest demo mode (`run_demo.py`) with session, CSRF, rate and concurrency checks. MySQL/account mode remains functional without AI; do not enable public AI before adding per-user authorization, budget controls, privacy disclosures and review. Model output is untrusted, limited to allowed form parameters and strictly validated; no code execution, project mutation or automatic geometry generation. The original form does not capture all customer requirements; AI may omit or misunderstand them. Review original brief and unresolved items independently. No statutory, engineering or market verification is provided by the LLM. The provider adapters and session validation tests use mocks, not live credentials or local inference. IFC runtime availability is independent of this change.

## GitHub
From clean V2 checkout create a branch. `git apply --check ~/Downloads/architectural_ai_upgrade.patch` then `git apply ~/Downloads/architectural_ai_upgrade.patch`. If check fails, do not force. Test, review and stage only intended files. Never commit .env.
