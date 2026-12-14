# Bish (बिष): antivenom availability, redistribution & snakebite forecasting

Design spec: [decription.md](decription.md).

```
core/      bish_core: SMS grammar, stock ledger, expiry, cold chain, locator,
           redistribution (greedy + MILP), trust scoring, burden atlas, XGBoost forecasting
backend/   bish_api: FastAPI service wrapping bish_core (REST API + SMS webhook)
frontend/  React (Vite) app: public locator + control-tower dashboard
```

## Quickest way: double-click `start.bat` (Windows)

It builds the website, starts the server and opens http://localhost:8000/login. On the sign-in page, open **Demo accounts** and click one to fill the form. Close the window to stop the server. To change the port, set `BISH_PORT` (for example `set BISH_PORT=8010`). The forecast trains in the background for about 1 minute after start.

> On this machine plain `python` may be a different install with no packages. `start.bat` picks `py -3.10` automatically. Do the same if you run things by hand.

You stay signed in when the server restarts. On first run, `start.bat` creates a private signing key in `.bish-secret` (ignored by git) and reuses it. Delete that file to sign everyone out. Accounts made with **Create account** still reset on restart unless `BISH_DATA_DIR` is set.

Each role only sees the pages and buttons it can use. The offline demo follows the same rules as the server.

Signing in needs a real account. A random email and password are rejected. **Create account** makes a read-only *viewer*. An admin must give it a role (`PATCH /api/v1/users/{email}/role`) before it can plan transfers or send SMS reports.

## Run it by hand (two terminals, for development)

**1. Backend** (Python 3.10+; needs numpy, pandas, scipy, scikit-learn, xgboost, fastapi, uvicorn)

```bash
cd backend
BISH_SECRET=change-me py -3.10 -m uvicorn bish_api.main:app --port 8000
```

* API docs: http://localhost:8000/docs
* `BISH_DEMO=1` (default) seeds a **SIMULATED** network: 41 facilities and about 1,270 vials. Every figure is labelled `simulated`.
* The forecast trains in the background after startup (about 1 minute). `/api/v1/forecast` returns 503 until it is ready.
* Demo accounts (password `bish-demo-2026`):

  | Account | Role |
  |---|---|
  | `officer@bish.demo` | Provincial officer |
  | `admin@bish.demo` | National admin |
  | `incharge@bish.demo` | Facility in-charge, scoped to the simulated stockout facility |
  | `researcher@bish.demo` | Researcher |

**2. Frontend** (Node 18+)

```bash
cd frontend
copy .env.example .env.local    # Windows cmd/PowerShell (macOS/Linux: cp). VITE_USE_API=1 -> use the backend
npm install
npm run dev                     # http://localhost:5173, /api is proxied to :8000
```

Without `VITE_USE_API=1`, the frontend runs fully offline on an in-browser simulated store.

**Single process:** run `npm run build`, then start the backend. FastAPI serves `frontend/dist` with SPA routing.

## Credits

The intro footage is an edited excerpt of [“Snake, Cobra, Serpent” by FestiMania](https://pixabay.com/videos/snake-cobra-serpent-snake-tongue-143409/), used under the [Pixabay Content License](https://pixabay.com/service/license-summary/). The edit is cropped, trimmed to 2.2 s, regraded and overlaid with original motion design. Details are in `frontend/public/intro/CREDITS.txt`.

## Tests

```bash
cd core && python -m pytest       # 86 tests
cd backend && python -m pytest    # 20 tests
```

## Key environment variables (backend)

| Variable | Default | Meaning |
|---|---|---|
| `BISH_SECRET` | random per process | Token signing key. Set it, or sessions end on restart. |
| `BISH_DEMO` | `1` | Seed SIMULATED data and enable `/sms/simulate`. |
| `BISH_DATA_DIR` | unset | Persist state as a JSON snapshot in this folder. |
| `BISH_PANEL_CSV` | unset | Real district × month panel for forecasting (non-demo). |
| `BISH_P_ENVENOMED`, `BISH_VIALS_PER_CASE` | 0.5, 10 | **Placeholders.** Set from the national guideline. |
| `BISH_CORS_ORIGINS` | `http://localhost:5173` | Allowed browser origins. |

## SMS gateway

Point your SMS provider's inbound webhook at `POST /api/v1/sms/inbound`. It accepts JSON (`from`, `text`, `message_id`) or Twilio-style form fields (`From`, `Body`, `MessageSid`). Register reporter phones with `POST /api/v1/senders` (admin).

Outgoing messages currently go to an in-memory outbox (`GET /api/v1/sms/outbox`). Add a real gateway adapter in `backend/bish_api/gateway.py`.
