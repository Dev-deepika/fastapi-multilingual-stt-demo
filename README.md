# Multilingual Speech-to-Text Demo (FastAPI + Azure AI Speech)

A production-style FastAPI service that demonstrates how **Azure AI Speech** solves
the **multilingual clinical transcription** problem (Hindi / Tamil / Telugu /
Malayalam / Kannada) for Indian healthcare workloads.

> **One-click deploy**: provisions an Azure AI Speech resource in **your**
> subscription. You then run the FastAPI app locally (or in a container) and
> point it at the deployed endpoint via `.env`.

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2FDev-deepika%2Ffastapi-multilingual-stt-demo%2Fmain%2Fazuredeploy.json)

> The button above deploys the Bicep/ARM template from this repo's `main` branch.
> If you fork it, update the `Dev-deepika/fastapi-multilingual-stt-demo` path in the badge URL
> to your own `<user>/<repo>`. Alternatively, use the [scripts/deploy.ps1](scripts/deploy.ps1) or
> [scripts/deploy.sh](scripts/deploy.sh) helper, or `az deployment` directly.

---

## Quick start (6 lines)

Prereqs: an Azure subscription, [Azure CLI](https://aka.ms/installazurecli), Python 3.10+.

```powershell
git clone <repo-url> ; cd <repo-folder>
az login
.\scripts\deploy.ps1                       # answers 4 prompts, writes .env
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Then open **<http://localhost:8000/>** for the demo UI.

> If your tenant disables local-key auth on Cognitive Services (you'll see
> `403 AuthenticationTypeDisabled`), follow [Authentication modes](#authentication-modes)
> to switch to Entra-ID auth. It takes two extra `az` commands.

---

## Table of contents

1. [Why this demo matters](#why-this-demo-matters)
2. [What gets deployed](#what-gets-deployed)
3. [Architecture](#architecture)
4. [Deploy in your subscription](#deploy-in-your-subscription)
5. [Run the FastAPI app](#run-the-fastapi-app)
6. [API reference](#api-reference)
7. [Project layout](#project-layout)
8. [Demo talking points](#demo-talking-points)
9. [Production considerations](#production-considerations)
10. [Tear down](#tear-down)

---

## Why this demo matters

| Customer pain | This solution |
|---|---|
| Inaccurate transcription for Indian regional languages | Sends 5 Indian locales to Azure's language-ID model in a single call |
| Clinicians won't pick a language before recording | Auto-detect locale per utterance — no UX friction in the ward |
| Cost & scalability concerns | Optional `preferred_language` pins a single locale for cheaper/faster runs |
| PHI / privacy | Logs metadata only — never audio bytes or transcript text |
| Hospital-wide rollout | 12-factor config, async I/O, stateless container — scales horizontally |

---

## What gets deployed

The Bicep template ([infra/main.bicep](infra/main.bicep)) provisions exactly **one**
resource in your subscription:

| Resource | SKU / Tier | Region | Purpose |
|---|---|---|---|
| `Microsoft.CognitiveServices/accounts` (kind = `SpeechServices`) | `S0` (Standard) | parameterised (default `centralindia`) | Hosts the Speech-to-Text Fast Transcription API |

- A **system-assigned managed identity** is enabled on the Speech account, so
  you can later swap key-auth for Entra-ID auth from a Container App / App
  Service.
- A **custom subdomain** is configured (required for Entra-ID auth and private
  endpoints).
- **No keys, endpoints, or tenant-specific names are hard-coded** anywhere in
  the repo. All identifying values are parameters supplied at deploy time.

> The FastAPI app itself runs locally during the demo. A `Dockerfile` is
> included if you want to push it to Azure Container Apps / App Service later —
> see [Production considerations](#production-considerations).

---

## Architecture

```
   Hospital app / dictation device
              │  HTTPS (multipart .wav)
              ▼
   ┌────────────────────────────┐
   │  FastAPI (this service)    │
   │  Local dev OR              │
   │  Azure Container Apps      │
   └─────────────┬──────────────┘
                 │  REST (Ocp-Apim-Subscription-Key
                 │   or Entra-ID Bearer token)
                 ▼
   ┌────────────────────────────┐
   │  Azure AI Speech           │  ← region you choose (e.g. Central India)
   │  Fast Transcription API    │     keeps audio in-country for residency
   └────────────────────────────┘
```

---

## Deploy in your subscription

Pick **one** of the three options below.

### Option 1 — Deploy to Azure button (fastest)

Click the **Deploy to Azure** badge at the top of this README. Azure Portal
opens a custom-deploy blade where you supply:

| Parameter | Example | Notes |
|---|---|---|
| Subscription | *your sub* | Where the Speech resource will live |
| Resource group | `rg-stt-demo` | Created if it doesn't exist |
| Region | `centralindia` | Pick one close to your users |
| Name prefix | `sttdemo` | 3–15 lowercase chars; used for resource names |
| Speech SKU | `S0` | `F0` does **not** support Fast Transcription |
| Disable local auth | `false` | Set `true` to require Entra-ID auth |

After ~30s the deployment completes. Grab the key/endpoint and write them into
`.env` (see [Run the FastAPI app](#run-the-fastapi-app)).

> The button URL points at `azuredeploy.json` (the ARM template compiled from
> `infra/main.bicep`). To make the button work for **your fork**, replace
> `<YOUR-GITHUB-USER>/<YOUR-REPO>` in the badge URL.

### Option 2 — Interactive helper script

The helper scripts prompt for everything, deploy, fetch the key, and **write
`.env` for you** automatically.

**Windows / PowerShell:**

```powershell
.\scripts\deploy.ps1
# or non-interactive:
.\scripts\deploy.ps1 -SubscriptionId <sub-id> -ResourceGroup rg-stt-demo `
                     -Location centralindia -NamePrefix sttdemo
```

**macOS / Linux / WSL:**

```bash
chmod +x ./scripts/deploy.sh
./scripts/deploy.sh
# or non-interactive:
./scripts/deploy.sh -s <sub-id> -g rg-stt-demo -l centralindia -p sttdemo
```

The scripts:
- Verify `az` is installed and you're signed in (run `az login` if needed)
- Prompt for any missing parameters (subscription, RG, region, name prefix)
- Run `az deployment group create` against `infra/main.bicep`
- Fetch the primary key with `az cognitiveservices account keys list`
- Write `AZURE_SPEECH_KEY` + `AZURE_SPEECH_ENDPOINT` into `.env`
- **Never echo the key to the console**

### Option 3 — Plain `az` CLI

```bash
SUB="<your-subscription-id>"
RG="rg-stt-demo"
LOC="centralindia"
PREFIX="sttdemo"

az account set --subscription "$SUB"
az group create --name "$RG" --location "$LOC"

az deployment group create \
  --resource-group "$RG" \
  --template-file infra/main.bicep \
  --parameters namePrefix="$PREFIX" location="$LOC" speechSku=S0

SPEECH_NAME=$(az deployment group show -g "$RG" -n main --query properties.outputs.speechAccountName.value -o tsv)
ENDPOINT=$(az deployment group show   -g "$RG" -n main --query properties.outputs.speechEndpoint.value   -o tsv)
KEY=$(az cognitiveservices account keys list -g "$RG" -n "$SPEECH_NAME" --query key1 -o tsv)

cat > .env <<EOF
AZURE_SPEECH_KEY=$KEY
AZURE_SPEECH_ENDPOINT=$ENDPOINT
AZURE_SPEECH_API_VERSION=2025-10-15
MAX_UPLOAD_SIZE_MB=25
LOG_LEVEL=INFO
EOF
```

---

## Run the FastAPI app

```powershell
# 1. Create venv & install deps
python -m venv .venv
.\.venv\Scripts\Activate.ps1            # Windows
# source .venv/bin/activate             # macOS/Linux
pip install -r requirements.txt

# 2. Ensure .env has the values from the deployment step above
#    (deploy.ps1 / deploy.sh already wrote it for you)

# 3. Run
uvicorn app.main:app --reload --port 8000
```

Open <http://localhost:8000/> for the demo UI (upload or record audio) and
<http://localhost:8000/docs> for Swagger.

### Authentication modes

The app supports **two** auth modes against Azure Speech and picks one
automatically:

| Mode | When | How |
|---|---|---|
| **API key** | `AZURE_SPEECH_KEY` is set in `.env` | Sent as `Ocp-Apim-Subscription-Key` header |
| **Entra ID (token)** | `AZURE_SPEECH_KEY` is blank/unset | Uses `DefaultAzureCredential` → `https://cognitiveservices.azure.com/.default` |

If your tenant has an Azure Policy that **disables local (key) auth** on
Cognitive Services accounts (very common in enterprise tenants), the helper
scripts will still write a key into `.env`, but the API will return
`403 AuthenticationTypeDisabled` when the app uses it. Switch to Entra-ID auth:

```powershell
# 1. Clear the key
(Get-Content .env) -replace '^AZURE_SPEECH_KEY=.*', 'AZURE_SPEECH_KEY=' | Set-Content .env

# 2. Grant your signed-in user the Speech User role on the resource
$user = az ad signed-in-user show --query id -o tsv
$rid  = az cognitiveservices account list -g <your-rg> --query "[0].id" -o tsv
az role assignment create --assignee-object-id $user --assignee-principal-type User `
  --role "Cognitive Services Speech User" --scope $rid

# 3. Make sure 'az login' is current, then restart the app
uvicorn app.main:app --reload --port 8000
```

In Azure (Container Apps / App Service / AKS), enable a system-assigned
managed identity on the host and grant **it** the same role — no code change
needed.

### Or run in Docker

```bash
docker build -t stt-demo .
docker run --rm -p 8000:8000 --env-file .env stt-demo
```

---

## API reference

### `POST /api/v1/transcribe`

Upload a `.wav` clinical recording and receive a transcript with detected language.

**Form fields:**
- `audio` (file, required) — `.wav` file, ≤ `MAX_UPLOAD_SIZE_MB` (default 25 MB)
- `preferred_language` (string, optional) — BCP-47 locale (e.g. `ta-IN`). When
  set, only this locale is sent to Azure (cheaper + faster). When omitted, the
  full Indian locale set is sent for maximum multilingual accuracy.

**Sample — auto multilingual (default):**

```bash
curl -X POST "http://localhost:8000/api/v1/transcribe" \
  -F "audio=@sample_hindi.wav;type=audio/wav"
```

**Sample — cost-optimised single locale:**

```bash
curl -X POST "http://localhost:8000/api/v1/transcribe" \
  -F "audio=@sample_tamil.wav;type=audio/wav" \
  -F "preferred_language=ta-IN"
```

**Sample response:**

```json
{
  "transcribed_text": "मरीज को रक्तचाप की दवा जारी रखें।",
  "identified_language": "hi-IN",
  "average_confidence": 0.94,
  "phrases": [
    { "text": "मरीज को रक्तचाप की दवा जारी रखें।", "locale": "hi-IN",
      "confidence": 0.94, "offset_ms": 0, "duration_ms": 4200 }
  ],
  "processing_time_seconds": 1.812,
  "locales_requested": ["ta-IN","hi-IN","te-IN","ml-IN","kn-IN"],
  "duration_ms": 4200
}
```

### `GET /api/v1/transcriptions/history`

Mocked recent-transcription list. In production this would back onto Cosmos DB
or PostgreSQL with row-level encryption + audit trail.

### `GET /health`

Liveness probe for Container Apps / AKS / App Service.

---

## Project layout

```
.
├── app/
│   ├── main.py                          FastAPI app + request-timing middleware
│   ├── api/routes/
│   │   ├── transcription.py             POST /api/v1/transcribe, GET history
│   │   └── health.py                    GET /health
│   ├── services/
│   │   └── azure_speech_service.py      Azure STT client (httpx + retry)
│   ├── schemas/
│   │   └── transcription.py             Pydantic request/response models
│   └── core/
│       ├── config.py                    pydantic-settings (.env driven)
│       └── logging.py                   PHI-safe structured logging
├── infra/
│   ├── main.bicep                       Speech resource (parameterised)
│   └── main.parameters.sample.json      Sample params (placeholders only)
├── scripts/
│   ├── deploy.ps1                       Interactive deploy (PowerShell)
│   └── deploy.sh                        Interactive deploy (bash)
├── azuredeploy.json                     ARM template (compiled from bicep)
├── azuredeploy.parameters.json          Deploy-to-Azure button parameters
├── Dockerfile                           Container image for the FastAPI app
├── .env.example                         Template; never contains real values
├── requirements.txt
└── README.md
```

---

## Demo talking points

1. **Multilingual accuracy lever** — `definition.locales` is the single most
   impactful field. Compare a request with all 5 locales vs. a single locale
   on a Hindi clip mis-tagged as Tamil.
2. **Cost-vs-accuracy trade-off** — `preferred_language` form field. Pin a
   locale where the department is monolingual (e.g. Chennai Tamil OPD); keep
   auto-detect for mixed wards.
3. **Privacy / compliance** — middleware logs only `method`, `path`, `status`,
   `elapsed_ms`. Service logs only filename, size, locales — never bytes or
   text. Aligns with India DPDP Act / HIPAA safe-harbour guidance.
4. **Reliability** — retry-once on 5xx/429, transport errors, and timeouts.
5. **Operability** — `/health` liveness probe for Container Apps / AKS;
   stateless design enables horizontal autoscale across all hospitals from a
   single deployment.
6. **Data residency** — Speech resource is deployed in `centralindia` by
   default; audio never leaves the country.
7. **Future / streaming** — same locale list works with Azure Speech SDK's
   continuous recognition over WebSockets for live OPD dictation. History API
   is mocked here; in prod it would persist to Cosmos DB with encryption at
   rest.

---

## Production considerations

| Concern | Recommended next step |
|---|---|
| Auth | Set `disableLocalAuth=true` at deploy, run the FastAPI app on a service with managed identity (Container Apps / App Service / AKS), and request tokens against `https://cognitiveservices.azure.com/.default`. Assign the identity the **Cognitive Services Speech User** role. |
| Network | Add a Private Endpoint and disable public network access. |
| Secrets | Store the key in Azure Key Vault; mount it via Container Apps secret references rather than env vars. |
| Throughput | Speech Fast Transcription has per-region request limits. For higher concurrency, deploy multiple Speech accounts and load-balance, or use the **Batch Transcription** API for large back-catalogs. |
| Storage | Persist transcripts in Cosmos DB (encryption at rest + RU autoscale) with an audit log in Log Analytics. |
| Live dictation | Add a second route using `azure-cognitiveservices-speech` SDK's continuous recognition over WebSockets. |
| Hosting | Build `Dockerfile`, push to ACR, deploy to Azure Container Apps with the managed identity above. |

---

## Tear down

```powershell
az group delete --name <your-resource-group> --yes --no-wait
```

That deletes the Speech resource and everything in the resource group. Local
`.env` and `.venv` are unaffected; remove them manually if desired.
