# Integration profiles

## Isolation

Only the local demo profile starts by default. The browser has no external credentials. .local and .env are excluded from Git and Docker. No remote has been created. Use the local API on loopback with the supplied synthetic fixtures. Never use the application to contact emergency services. No model can write dispatch state. The optional review utilities operate on a fixed synthetic example and a mathematical rubric. No cloud requests were made in this build.

Run commands below from the repository in the activated virtual environment. PowerShell can invoke `.venv/Scripts/python.exe` directly in place of `python`. POSIX can use `.venv/bin/python`.

## Storage

`python -m backend.app.persistence.profile verify` starts a pinned PostGIS container on 127.0.0.1:55437, generates random local database secrets if absent, applies migrations and runs the parametrised repository tests. Each PostgreSQL test uses a new disposable schema. SQLite is the default. The PostgreSQL application role uses its own database and does not require cluster administrator credentials. `python run.py scale` starts the API against PostgreSQL. Stop it with Ctrl+C before returning to the native profile.

For an isolated database set DATABASE_URL explicitly and run `python -m backend.app.persistence.profile backup artifacts/snapshot.json`. Set DATABASE_URL to a different empty database before `python -m backend.app.persistence.profile restore artifacts/snapshot.json`. Never commit backups. The restore checks schema compatibility, refuses a populated target and checks row counts. Backups preserve capability hashes, never the browser token. SQLite and PostGIS share the journal contract and a bounded geographic query. SQLite uses numeric bounds. PostGIS uses indexed geography through geometry intersection. The projection and routing algorithms remain in Python in both profiles.

## Matched road benchmark

```sh
python -m scripts.valhalla prepare
docker compose --profile routing up -d --wait --force-recreate valhalla
python -m scripts.valhalla benchmark
docker compose --profile routing stop valhalla
```

The Python osmium wheel is pinned. The script derives a PBF from the same OSM corridor, stores it under .local and starts a local Valhalla service on port 58002. Valhalla uses auto costing and its own graph-building conventions. See [comparison output](valhalla.json) for individual reachability, snap offsets, Hausdorff distances and latencies. Compare time with caution given different speeds and turn costs. No route provider is silently substituted on failure. 28 queries are a corridor regression, not a routing certification. This service is a separate benchmark and does not override synthetic restrictions in the interactive planner.

## Optional offline model demonstrations

```sh
python -m backend.app.integrations.models none explain
python -m pip install --only-binary=:all: -r backend/app/integrations/speech.txt
python -m backend.app.integrations.speech prepare
python -m backend.app.integrations.speech smoke
python -m backend.app.integrations.speech review
python -m backend.app.integrations.local prepare
python -m backend.app.integrations.local smoke
```

Preparation retrieves public dependencies using HTTPS and checks pinned SHA-256 values. The speech tool uses local Windows System.Speech or espeak-ng with the project phrase only. It feeds synthetic 16 kHz mono samples to the tiny English [Whisper implementation](https://github.com/ggml-org/whisper.cpp). The draft is discarded unless the reviewer selects an answer and enters CONFIRM. Review creates an isolated in-memory observation. Nothing is uploaded or recorded from a microphone. The optional pywhispercpp binary wheel must exist for the chosen platform.

The local language model uses [Qwen2.5 0.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) in a temporary loopback [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13712) process on port 58003, with a temporary access token. On Windows the tool prepares the CPU archive. On other platforms install llama-server b13712 on PATH and use espeak-ng. Leave at least 1 GB of free memory for the optional model stage. Both models and the audio file stay out of source control. Model evaluations do not certify translations.

## External review boundary

The CLI supports a capability-only check such as `python -m backend.app.integrations.models deepseek review --check`. The checked-in defaults block it. Configuration requires a provider-specific OQ_MODEL, OQ_PROVIDER_TOKEN and explicit external approval and price-check flags. Vertex additionally requires OQ_PROJECT, and cloud Qwen requires OQ_WORKSPACE. Recheck identifiers, regional availability, account access, retention and current pricing before seeking specific separate permission. Neither a subscription nor these configuration fields are authorisation to incur a charge.

| Capability | Interface checked | Verification boundary |
|---|---|---|
| GPT-6 engineering review | [Model catalogue](https://developers.openai.com/api/docs/models) and [Responses](https://developers.openai.com/api/reference/resources/responses/methods/create) | gpt-6.3-astra request shape tested via local transport. No account or billing verification |
| Astra Pro | No separate verified identifier or protocol | Unavailable path tested. No alias inferred |
| DeepSeek review | [Chat completions](https://api-docs.deepseek.com/) | Mock transport only |
| OpenRouter gateway | [API quickstart](https://openrouter.ai/docs/quickstart) | Mock transport only |
| Gemini explanation or translation | [OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai) | Mock transport only |
| Vertex AI | [OpenAI-compatible calls](https://cloud.google.com/vertex-ai/generative-ai/docs/migrate/openai/overview) | Mock transport only, project and region unverified |
| Qwen hosted wording | [DashScope compatibility](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope) | Mock transport only, Singapore workspace required |

Explanation output can only reorder existing evidence keys. Wording checks produce categorical labels. Review findings contain a severity, topic, risk and proposed adversarial test. All responses pass bounded, strict parsing. tests/test_integrations.py covers unavailable credentials, timeouts, malformed replies, fabricated facts, outages, rate limits, human consent, translation errors and additive fields. FixtureSource and ReplaySource exercise the same validated intake, telemetry, caller and traffic frame. SyntheticReceipt only acknowledges an existing approval. Historical data import remains disabled and accepts reviewed aggregates only, as described in EVALUATION.md.
