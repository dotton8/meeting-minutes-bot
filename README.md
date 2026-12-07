# Meeting Minutes Bot

CS 345 Azure AI Speech semester project. Record or upload a meeting clip and get the transcript, the decisions made, action items with an owner and due date, and a spoken summary.

## Architecture

```
Audio (browser mic or file)
  → ffmpeg: 16 kHz mono WAV
  → Azure AI Speech (F0): continuous recognition            POST /transcribe
  → Azure AI Language (F0): key phrases, NER, sentiment      POST /analyze
  → Minutes rules: decisions, action items (owner + due date)
  → Azure Neural TTS (F0): spoken summary                    POST /process (full pipeline)
  → Application Insights telemetry                           (Part G)
```

| File | Role |
|---|---|
| `app.py` | Flask app and endpoints |
| `pipeline/audio.py` | Upload validation and ffmpeg conversion (HTTP 415 on bad audio) |
| `pipeline/speech.py` | Continuous speech-to-text with word timings and confidence |
| `pipeline/language.py` | Azure AI Language calls |
| `pipeline/minutes.py` | Decision, action-item and completion detection |
| `pipeline/tts.py` | Summary text and Neural TTS (MP3, base64) |
| `static/index.html` | Recorder and upload page |
| `telemetry.py` | Application Insights setup, custom metrics, pipeline events, session log (Part G) |

## Setup (local)

Requires Python 3.11+, ffmpeg and the Azure CLI.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
az login
bash scripts/provision.sh        # Part A: creates resources, writes .env
python app.py                    # http://localhost:5000
```

## API

```bash
curl -F "audio=@meeting1.wav" http://localhost:5000/transcribe
curl -H "Content-Type: application/json" -d '{"text":"Jake, can you update the deck by Friday?"}' http://localhost:5000/analyze
curl -F "audio=@meeting1.wav" -F "meeting_date=2026-11-16" http://localhost:5000/process
```

`GET /meetings/{id}/ics` downloads a meeting's action items as a calendar file (one all-day event per due date).

`GET /telemetry-summary` returns session averages (confidence, per-stage latency, action items per meeting).

Errors return JSON `{"error": ..., "status": ...}`: 400 missing input, 413 file over 25 MB, 415 unsupported or undecodable audio, 422 no speech recognized, 502 Azure service failure.

## Telemetry (Part G)

Every `/process` call emits a `pipeline.process` span with three child spans (`stage.speech_to_text`, `stage.language_analysis`, `stage.text_to_speech`), the standard custom metrics (`stt_confidence`, `stage_*_ms`, ...), and the domain metric **`action_items_per_meeting`**.

## Deploy (Part F)

Resources live in **West US 2** (Azure for Students region policy). App Service F1 and B1 quotas are 0 on this subscription in every allowed region, so the app is deployed to **Azure Container Apps** instead:

```bash
az login
bash scripts/deploy_containerapp.sh   # deploys the image GitHub Actions built, prints the HTTPS URL
```

Azure for Students also blocks ACR Tasks (cloud image builds), so **GitHub Actions** (`.github/workflows/build-image.yml`) runs the tests on every push to `main` and, if they pass, builds the image and publishes it to `ghcr.io/dotton8/meeting-minutes-bot`. The `Dockerfile` installs ffmpeg and the Speech SDK's native libraries. `/health` reports the commit the running image was built from. Only committed files are uploaded; `.env` is never deployed. `startup.sh` is kept for App Service if quota becomes available.

## Tests

```bash
python -m pytest -q
```

The tests stub out Azure, so they run without keys. ffmpeg conversion and the minutes rules are tested for real.

## Part I extensions (built)

- **Track 1** (`pipeline/tracker.py`): every action item is saved to Azure Cosmos DB (free tier, database `minutes`, containers `meetings` and `action_items`, partition key `/team`). Each new meeting closes open items someone reports done (same owner + a shared content word), flags open items past their due date as overdue, and returns them as `minutes.carried_over`; the spoken summary names them. `GET /action-items?status=open` lists stored items. Traced as the `stage.track_action_items` span with metrics `track_items_overdue` and `track_items_closed`. Setup: `bash scripts/setup_cosmos.sh` (key stored as a Container Apps secret).
- **Track 2** (`.github/workflows/build-image.yml`): test → build image → deploy on every push to `main`. The deploy job signs in with OpenID Connect (`scripts/setup_oidc.sh` creates the Entra app, a Contributor role scoped to `cs345-speech-rg`, and a federated credential trusting only `main` of this repo), rolls the Container App to the new image, and fails unless `/health` reports the new commit.

## Part I extensions (original plan)

- **Track 1: Action items that carry across meetings.** Action items are stored in Azure Cosmos DB and stay open until resolved. Later meetings close them when someone reports them done, and the app flags overdue items.
- **Track 2: CI/CD.** A GitHub Actions workflow runs the tests and deploys to App Service on every push to `main`, using OpenID Connect (no stored credentials).

## Cleanup

```bash
az group delete --name cs345-speech-rg --yes --no-wait
```
