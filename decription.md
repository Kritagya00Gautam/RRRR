SNAKEBITE

# Bish (बिष) — Antivenom Availability, Redistribution & Snakebite Forecasting System

> **Working names:** *Bish* (product / brand, from the Nepali word for venom) · *AARS — Antivenom Availability and Redistribution System* (system / government-facing name)
>
> **Core promise:** *Find the nearest **verified** antivenom stock, prevent expiry waste, and move vials to where snakebites are about to happen.*
>
> **One-line pitch for judges:** *Google Maps tells you the nearest clinic. Bish tells you the nearest clinic that actually has antivenom right now, and tells the Ministry where the next 500 bites will happen before the monsoon arrives.*

---

## Table of Contents

1. [Problem & Evidence](#1-problem--evidence)
2. [The Gap (What Exists vs. What Doesn't)](#2-the-gap-what-exists-vs-what-doesnt)
3. [Scope, Non-Goals & Design Principles](#3-scope-non-goals--design-principles)
4. [Users, Roles & How the System Is Used](#4-users-roles--how-the-system-is-used)
5. [System Architecture](#5-system-architecture)
6. [Tech Stack — What to Use](#6-tech-stack--what-to-use)
7. [What NOT to Use / NOT to Do](#7-what-not-to-use--not-to-do)
8. [Data Model](#8-data-model)
9. [Module 1 — SMS / USSD Stock Reporting](#9-module-1--sms--ussd-stock-reporting)
10. [Module 2 — Inventory Ledger, Expiry & Cold Chain](#10-module-2--inventory-ledger-expiry--cold-chain)
11. [Module 3 — Emergency Antivenom Locator](#11-module-3--emergency-antivenom-locator)
12. [Module 4 — Redistribution Engine ("Smart Reverse Pooling")](#12-module-4--redistribution-engine-smart-reverse-pooling)
13. [Module 5 — Forecasting & Burden Atlas (XGBoost)](#13-module-5--forecasting--burden-atlas-xgboost)
14. [Module 6 — Dashboards & Alerts](#14-module-6--dashboards--alerts)
15. [Clinical Triage & Bite Classification (Data Capture Only)](#15-clinical-triage--bite-classification-data-capture-only)
16. [Data Trust: Making "In Stock" Actually Mean In Stock](#16-data-trust-making-in-stock-actually-mean-in-stock)
17. [Security, Privacy & Regulation](#17-security-privacy--regulation)
18. [Efficiency & Performance Playbook](#18-efficiency--performance-playbook)
19. [API Design](#19-api-design)
20. [Repository Structure](#20-repository-structure)
21. [Simulated Data Strategy (Honest Demo)](#21-simulated-data-strategy-honest-demo)
22. [Build Plan: Hackathon → Pilot → National](#22-build-plan-hackathon--pilot--national)
23. [Demo Script for Judges](#23-demo-script-for-judges)
24. [Success Metrics & Evaluation](#24-success-metrics--evaluation)
25. [Risks & Mitigations](#25-risks--mitigations)
26. [Future Extensions](#26-future-extensions)
27. [Fact-Check Register (Verify Before Quoting)](#27-fact-check-register-verify-before-quoting)
28. [Glossary](#28-glossary)

---

## 1. Problem & Evidence

### 1.1 Global burden

| Claim | Figure | Source |
|---|---|---|
| People bitten daily | ~7,400 | [WHO](https://www.who.int/activities/preventing-and-controlling-snakebite-envenoming) |
| Deaths daily | 220–380 | WHO (same page) |
| Annual envenomings (WHO) | 1.8–2.7 million | [Trans R Soc Trop Med Hyg](https://academic.oup.com/trstmh/advance-article/doi/10.1093/trstmh/trae119/7931929) |
| Annual deaths (WHO) | 81,000–138,000 | same |
| Permanent disabilities | ~400,000/year | same |
| **2025 revised estimate** (PLOS Medicine, LSTM + Univ. of Kelaniya et al.) | **274,000–513,000 deaths/year**, 2.1–7 million envenomings, >800,000 disabilities | [SciTechDaily summary](https://scitechdaily.com/snakebites-are-far-deadlier-than-we-thought-new-study-reveals/) — **cite the original PLOS Medicine paper, not the news summary** |
| WHO 2030 target | 50% reduction in deaths & disability | WHO Snakebite Strategy (2019) |
| WHO access target | Quality antivenom within ~4–6 h travel of at-risk communities | WHO (verify exact wording) |

### 1.2 The cure exists — access is the problem

* High-quality antivenom is the most effective treatment for most snake envenoming and is on the **WHO Essential Medicines List**.
* "Most deaths and serious consequences of snake bites are entirely preventable by making safe and effective antivenoms more widely available and accessible." — [UNDRR](https://www.undrr.org/understanding-disaster-risk/terminology/hips/bi0605)
* WHO explicitly recommends **inventory systems that visualise facility locations, antivenom types, and quantities**, plus cold-chain maintenance and staff training ([WHO IRIS](https://iris.who.int/rest/bitstreams/1480546/retrieve)). **Bish is a direct implementation of that recommendation.**

### 1.3 2026 is getting worse

* **South Africa:** stockout of most antivenom serums including polyvalent ([Daily Maverick, 2026-06-05](https://www.dailymaverick.co.za/article/2026-06-05-sas-antivenom-crisis-deepens-as-major-stockouts-are-set-to-last-until-july.md)).
* **Nigeria:** 98% of surveyed respondents reported challenges administering antivenom ([Guardian Nigeria](https://guardian.ng/?p=2774725)).
* **Nepal (2026 peak season):** nationwide shortage. Government reported **1,269 vials nationally** — 138 central store, 444 provincial supply centres, 465 treatment centres — and used **"reverse pooling"** (manual transfer between facilities) to cope ([Hamro Patro](https://www.hamropatro.com/en/news/detail/4193306048747267-life-saving-medicines-face-severe-shortage-across-nepal)). Fresh supply could take **>2 weeks** to reach treatment centres after supplier delivery ([Kathmandu Post, 2026-08-03](https://kathmandupost.com/health/2026/08/03/peak-snakebite-season-is-here-but-treatment-centres-are-running-out-of-antidote)).
  * ⚠️ Note: 138 + 444 + 465 = 1,047, not 1,269. The remaining ~222 are probably held elsewhere (e.g. district stores/hospitals). **Re-read the source before quoting the breakdown.**

### 1.4 Nepal's burden & the data crisis

* Terai estimate: **~37,661 bites and ~2,949 deaths/year**, ~200,799 DALYs lost annually (Lancet-group publication; verify exact citation). Other estimates: 1,000–2,700 deaths/year.
* **Under-reporting is massive.** Ministry of Health reported **480 bites / 22 deaths** for the year 2000; a community study in *one region* (eastern Nepal) found **4,078 bites / 396 deaths** the same year ([PMC10517267](https://pmc.ncbi.nlm.nih.gov/articles/PMC10517267), [WHO fact sheet](https://www.who.int/en/news-room/fact-sheets/detail/snakebite-envenoming)).
  * That's an ~**8.5× undercount of bites** and ~**18× undercount of deaths** — for a single region. This is why the forecasting module must model **reported** and **estimated true** burden separately (see §13.6).

### 1.5 Why hospitals lose money and stock

* Antivenom cost cited at **AUD 347–2,320 per ampoule**, shelf life 1–3 years; low-volume hospitals often stop stocking it ([PMC8310140](https://pmc.ncbi.nlm.nih.gov/articles/PMC8310140/)).
* **Shelf life (WHO):** lyophilised ≈ 5 years, store < 25 °C; liquid ≈ 2–3 years, store 2–8 °C, **never freeze** ([WHO IRIS](https://iris.who.int/bitstream/handle/10665/204464/B4508.pdf)).
* Vicious cycle: *low stock → no visibility → emergency transfers → delays → deaths → overstocking elsewhere → expiry → waste.*

---

## 2. The Gap (What Exists vs. What Doesn't)

| Exists | Example | Limitation |
|---|---|---|
| First-aid chatbots | **SnakeAid** (WhatsApp bot, Hack The Globe 2025, Devpost) | Advice only; no stock visibility |
| Snake ID / first-aid apps | Snakebite Assistant, SnakeBite911, regional ID apps | No supply-chain layer |
| Scattered stock-tracking mentions | Literature mentions apps with antivenom stock tracking ([leprosy-information.org](https://www.leprosy-information.org/bibcite/export/ris/bibcite_reference/102740)) | Not live, not shared, not national |
| Generic LMIS | DHIS2, OpenLMIS, eLMIS | Monthly aggregates, smartphone/desktop-centric, not antivenom-specific, no public locator |
| Manual reverse pooling | Nepal MoHP 2026 | Phone calls, slow, reactive, no data |

**What nobody has combined:**

1. A **live, shared, batch-level map** of antivenom stock updated from **basic phones via SMS**.
2. A **public "nearest clinic that actually has antivenom"** locator ranked by **road travel time**, not straight-line distance.
3. A **district × season bite forecast** that converts into **vial demand** and **pre-monsoon redistribution recommendations**.

### 2.1 Name check: "Bish"

A quick web search found **no snakebite/antivenom product named "Bish"**. Before committing, also check:

- [ ] Devpost, GitHub, Google Play, App Store search for "Bish"
- [ ] Domain availability (`bish.health`, `bish.app`, `bishnepal.org`, `getbish.org`)
- [ ] Nepal Department of Industry trademark register (if going beyond the hackathon)
- [ ] Slang/meaning check in target languages (English slang, Hindi, Maithili, Bhojpuri, Tharu, Swahili, Hausa, Yoruba) — avoid a name that is rude or confusing elsewhere in the tropics
- Fallbacks: **BishMap**, **Bish Sathi** (venom companion), **ASVfind**, **AARS**.

---

## 3. Scope, Non-Goals & Design Principles

### 3.1 Scope

Bish is a **logistics and decision-support layer** for:
Ministry of Health / EDCD · Provincial Health Supply Centres · Snakebite Treatment Centres (STCs) · hospitals · emergency responders · the public (locator only).

### 3.2 Non-goals (say this out loud to judges)

* ❌ Not a clinical decision tool. It does **not** tell anyone how many vials to give a patient. Clinicians follow the **Nepal National Guideline for Snakebite Management (EDCD)**.
* ❌ Not a self-diagnosis or "is this snake venomous?" tool.
* ❌ Not a marketplace and not a cross-border shipping tool. Cross-border movement goes through a **request-and-approval workflow** routed to national authorities.
* ❌ Not a replacement for phone-based coordination. Manual fallbacks remain.

### 3.3 Design principles

| # | Principle | Practical meaning |
|---|---|---|
| P1 | **Basic phone first** | Every reporting action works by SMS. The smartphone app is an upgrade, not a requirement. |
| P2 | **Verified > nearest** | Every stock figure has a *freshness timestamp* and *confidence badge*. Never show stale data as current. |
| P3 | **Product-specific, batch-level** | "Polyvalent ASV, batch X, expiry Y, 12 vials, cold chain OK" — never just "in stock". |
| P4 | **Government-owned** | Integrate with EDCD standards and HMIS/DHIS2; don't create a competing standard. |
| P5 | **Honest data** | Every record carries `data_source ∈ {real, simulated, estimated, modelled}`; simulated values are visibly labelled in the UI. |
| P6 | **Minimum patient data** | Anonymous case IDs; no names in the public or provincial layers. |
| P7 | **Explainable forecasts** | Every forecast shows its drivers (SHAP) and an uncertainty band. |
| P8 | **Boring, reliable tech** | One monolith, one database, deterministic parsing on the critical path. |

---

## 4. Users, Roles & How the System Is Used

### 4.1 Roles

| Role | Device | Main actions |
|---|---|---|
| **Health worker / pharmacist** at STC or health post | Basic phone (SMS) or Android PWA | Report stock, receipts, usage, cold-chain status, request emergency stock |
| **Facility in-charge** | Android PWA / web | Approve outgoing transfers, physical stock counts, view expiry alerts |
| **Provincial supply officer** | Web dashboard | Redistribution approvals, forecast review, procurement requests |
| **National admin (EDCD / MoHP)** | Web dashboard | National map, procurement forecast, audit, policy thresholds |
| **Emergency responder / ambulance (102)** | Phone / web | Find nearest verified stock, call ahead |
| **Public / family member** | Any phone: web, SMS, IVR | "Where is antivenom near me?" + first-aid do's and don'ts |
| **Researcher** | API (de-identified) | Burden maps, model evaluation |

### 4.2 User journeys

**Journey A — Family after a bite (the judge-winning story)**

```mermaid
sequenceDiagram
    participant F as Family member
    participant B as Bish (web / SMS)
    participant L as Locator service
    participant C as Clinic
    F->>B: Opens bish link OR sends SMS "SNAKE Bharatpur"
    B->>L: Location + time
    L->>L: Filter facilities with verified stock above minimum dose
    L->>L: Rank by road travel time, freshness, capability
    L-->>B: Top 3 facilities
    B-->>F: "Bharatpur Hospital 18 min, 24 vials, verified 2h ago. Call: 056-xxxxxx" + first-aid DOs and DON'Ts
    F->>C: Calls ahead / travels
    Note over B,C: Optional: soft reservation alert sent to clinic
```

**Journey B — Health worker on a basic phone**

```
Health worker → SMS to short code:  AV 12
Bish → reply:  "OK Dhangadhi PHC: 12 vials Polyvalent ASV recorded 09:14. Reply EXP to add expiry. Wrong? Reply UNDO"
```

**Journey C — Supply officer before monsoon**

1. Opens the forecast dashboard in **April/May**.
2. Sees: *"Kailali: forecast 410 bites (P90: 560) Jun–Sep; current stock covers 38% of P50 vial demand."*
3. Clicks **Generate redistribution plan** → engine proposes moves from low-risk hill districts with near-expiry surplus.
4. Approves → transfer tasks created → receiving facility confirms by SMS `RECV 40 B2311 EXP 0927`.

**Journey D — Expiry prevention**

90/60/30 days before expiry, the engine checks: *will this batch be used here before it expires (based on the forecast)?* If not → propose transfer to a higher-demand facility with valid cold chain.

---

## 5. System Architecture

### 5.1 High-level diagram

```mermaid
flowchart TD
    subgraph Channels["Input / Output Channels"]
        SMS["SMS / USSD gateway"]
        IVR["IVR voice line - Nepali"]
        PWA["Clinic PWA - offline capable"]
        WEB["Public locator web"]
        DASH["Admin dashboard"]
    end

    subgraph Core["Core Backend - FastAPI modular monolith"]
        PARSER["SMS parser - deterministic grammar"]
        INV["Inventory ledger - event sourced"]
        LOC["Locator service"]
        RED["Redistribution engine"]
        ALERT["Alerts and notifications"]
        AUTH["Auth and RBAC"]
        AUDIT["Audit log"]
    end

    subgraph Data["Data Layer"]
        PG[("PostgreSQL + PostGIS")]
        REDIS[("Redis - cache and queue")]
        OBJ[("Object storage - model artefacts, rasters")]
    end

    subgraph ML["Forecasting Pipeline - batch"]
        ETL["Ingest: HMIS, climate, crop calendar, population"]
        FEAT["Feature store - district x month"]
        XGB["XGBoost Poisson + quantile models"]
        SHAP["SHAP explanations"]
        DEM["Vial demand + safety stock"]
    end

    subgraph Ext["External Services"]
        OSRM["OSRM / Valhalla routing - OSM Nepal"]
        DHIS["DHIS2 / HMIS Nepal"]
        CLIM["CHIRPS rainfall, ERA5 temperature"]
        TEMP["Cold-chain temperature loggers"]
    end

    SMS --> PARSER --> INV
    IVR --> LOC
    PWA --> INV
    WEB --> LOC
    DASH --> RED
    DASH --> INV

    INV --> PG
    INV --> AUDIT
    INV --> ALERT
    LOC --> PG
    LOC --> REDIS
    LOC --> OSRM
    RED --> PG
    RED --> DEM
    ALERT --> SMS

    DHIS --> ETL
    CLIM --> ETL
    ETL --> FEAT --> XGB --> SHAP
    XGB --> DEM --> PG
    XGB --> OBJ
    TEMP --> INV
```

### 5.2 Architectural decisions

| Decision | Choice | Why |
|---|---|---|
| Service style | **Modular monolith** (one FastAPI app, clear internal modules) | A team of 1–5 can't operate microservices; modules can be split later |
| Source of truth for stock | **Append-only event ledger** (`stock_events`) + derived `current_stock` view | Full audit trail, easy to undo, no lost updates when SMS arrives out of order |
| Geospatial | **PostGIS** | Nearest-facility queries, district polygons, joins with stock in one SQL query |
| ML | **Offline batch** (weekly/monthly), results written back to Postgres | Forecasts don't need real-time inference; keeps the API fast and simple |
| Routing | **Self-hosted OSRM** with OpenStreetMap Nepal extract | Free, offline-capable, real road travel times; no per-request API bills |
| Messaging | Gateway adapter pattern (Twilio / Sparrow SMS / Africa's Talking) | Swap providers per country without touching business logic |
| Front end | **PWA**, not native app | One codebase, installable, offline cache, no app-store friction |

### 5.3 Request flow: "Where is antivenom near me?"

1. Client sends `lat, lon` (or district/palika name via SMS → geocoded to centroid).
2. PostGIS pre-filter: facilities within 150 km straight-line **with** `usable_vials ≥ min_dose` **and** freshness ≤ 72 h.
3. Look up cached travel-time matrix (H3 cell → facility); fall back to live OSRM `table` call.
4. Rank (see §11.3), return top 3–5 in < 300 ms (target).

---

## 6. Tech Stack — What to Use

### 6.1 Recommended stack

| Layer | Use | Why | Hackathon shortcut |
|---|---|---|---|
| Language | **Python 3.11+** | Same language for API, parser, and ML | — |
| API | **FastAPI** + Pydantic v2 | Fast, typed, auto OpenAPI docs | — |
| DB | **PostgreSQL 16 + PostGIS 3** | Transactions + geospatial in one place | Supabase or Neon free tier (both support PostGIS) |
| Time series (optional) | TimescaleDB extension | Temperature logs, stock history | Skip; plain tables are fine |
| Migrations | Alembic | Versioned schema | — |
| ORM / SQL | SQLAlchemy 2.0 or SQLModel; raw SQL for spatial queries | — | — |
| Cache / queue | **Redis** + **ARQ** or **Celery** | Alerts, SMS retries, scheduled jobs | APScheduler in-process |
| SMS (Nepal) | **Sparrow SMS**, **Aakash SMS** (local gateways), NTC/Ncell short code later | Local delivery, Nepali numbers | **Twilio trial** or a fake "SMS simulator" page in the demo |
| SMS (Africa) | **Africa's Talking** (SMS + USSD) | Wide coverage, USSD support | — |
| IVR (later) | Twilio Voice / local telco IVR with pre-recorded Nepali prompts | Low-literacy users | Skip |
| Front end | **Next.js (React) + TypeScript** or **SvelteKit** | PWA support, SSR for fast first load | Vite + React |
| UI | Tailwind CSS + shadcn/ui | Fast, accessible components | — |
| Maps | **MapLibre GL JS** + OpenStreetMap / Protomaps tiles | Free, offline tile packs possible | Leaflet + OSM tiles |
| Charts | Recharts / Apache ECharts / Plotly | Forecast bands, stock trends | — |
| Routing | **OSRM** (Docker) with Geofabrik Nepal extract; Valhalla as alternative | Real travel time | Precompute a matrix once, ship as CSV |
| Geocoding | Nominatim (self-host) + own palika/district gazetteer | Village names are poorly geocoded; own gazetteer is more reliable | District/palika lookup table only |
| ML | **XGBoost ≥ 2.0**, scikit-learn, **SHAP**, Optuna | Poisson/Tweedie + quantile objectives, explainability | Default params + small grid |
| Data wrangling | pandas or **Polars**, GeoPandas, xarray, rasterio, rioxarray | Climate rasters → district aggregates | Pre-aggregated CSVs |
| Spatial stats | **PySAL** (esda: Getis-Ord Gi*, Local Moran's I) | Hotspot detection | — |
| Optimisation | **Google OR-Tools** or PuLP | Min-cost-flow redistribution | Greedy rules (§12.2) |
| Experiment tracking | MLflow (optional) | Model versions | A `models/` folder + JSON metadata |
| Auth | Keycloak / Supabase Auth / FastAPI-Users + JWT; phone-number allow-list for SMS | RBAC | Hard-coded demo users |
| Observability | Sentry, Prometheus + Grafana, structured JSON logs | — | Sentry free tier |
| Deployment | **Docker Compose** on one VM (Hetzner/DigitalOcean/AWS Lightsail) or Render/Railway/Fly.io | Simple, cheap | Render/Railway |
| CI | GitHub Actions: lint (ruff), type check (mypy), tests (pytest) | — | Lint + tests only |
| Interop | **DHIS2 Web API**, FHIR (later), GS1 barcodes on vials | Plug into Nepal HMIS and supply systems | Mention in pitch |
| Barcode | ZXing / `html5-qrcode` in PWA | Scan GS1 DataMatrix on receipt (batch, expiry) | Manual entry |

### 6.2 External data sources for forecasting

| Data | Source | Resolution | Use |
|---|---|---|---|
| Reported snakebite cases & deaths | **Nepal HMIS (DHIS2)**, EDCD annual reports, Department of Health Services Annual Report | District × month (HMIS) / year | Target variable |
| Published district figures | Peer-reviewed studies (e.g. Terai burden study, eastern Nepal community study), WHO Snakebite Information & Data Platform | District / region | Calibration, under-reporting factor |
| Rainfall | **CHIRPS** daily/pentad | ~5 km | Monsoon onset, cumulative rain |
| Temperature, humidity | **ERA5 / ERA5-Land** (Copernicus) | ~9–30 km, hourly | Snake activity drivers |
| Vegetation | MODIS / VIIRS **NDVI/EVI** | 250 m–1 km, 16-day | Crop growth, cover |
| Flooding | Sentinel-1 / GloFAS | — | Floods push snakes into homes |
| Crop calendar | **FAO GIEWS crop calendar**, Ministry of Agriculture (paddy transplanting Jun–Aug, harvest Oct–Nov in Terai) | Region | Human exposure in fields |
| Population | **WorldPop**, Nepal Census 2021 | 100 m / ward | Rates per 100k, at-risk population |
| Agricultural workforce | Census 2021 occupation tables | District | Exposure proxy |
| Land cover | ESA WorldCover | 10 m | % cropland, forest, built-up |
| Elevation | SRTM / Copernicus DEM | 30 m | Terai vs hills vs mountains |
| Snake distribution | WHO Snakebite Information & Data Platform, published species distribution models (e.g. Longbottom et al., *Lancet* 2018 vulnerability map) | Grid | Species risk layer |
| Health facilities | Nepal Health Facility Registry, EDCD list of STCs, OSM `amenity=hospital/clinic` | Point | Locator, access-time feature |
| Roads | OpenStreetMap (Geofabrik) | — | Travel time |

---

## 7. What NOT to Use / NOT to Do

### 7.1 Technology to avoid (for now)

| Avoid | Why | Use instead |
|---|---|---|
| **Kubernetes / microservices** | Ops overhead kills small teams; no scale need yet | Docker Compose, modular monolith |
| **Blockchain for "vial traceability"** | Judges see it as buzzword; a signed append-only Postgres ledger gives the same audit trail | Event-sourced ledger + audit log |
| **MongoDB / Firebase as the stock DB** | Need ACID transactions (reserve/transfer) and geospatial joins with stock | Postgres + PostGIS |
| **LLM on the critical SMS path** | Non-deterministic; could turn "AV 12" into 120; hallucination in a life-critical number | Deterministic grammar; optional LLM *suggestion* with mandatory confirm-reply |
| **Native iOS/Android apps first** | Two codebases, app-store delays, rural users on basic phones | PWA + SMS |
| **Google Maps Directions API in production** | Per-request cost, ToS limits on caching, online-only | OSRM/Valhalla on OSM |
| **Straight-line ("as the crow flies") distance** | In hills/rivers, 10 km straight can be 3 h by road | Road travel time |
| **LSTM / Transformer forecasting on tiny data** | 77 districts × ~10 years monthly ≈ 9k rows; deep nets overfit and can't be explained | XGBoost + GLM baselines |
| **Random train/test split on time series** | Leaks the future; inflated scores; judges with ML background will catch it | Rolling-origin time-series CV + spatial block CV |
| **Snake photo AI to guide treatment** | Misidentification risk; clinicians treat syndromes, not photos; delays care | Optional photo stored for research only |
| **Building your own SMS modem farm** | Unreliable, telecom-regulation issues | Licensed SMS aggregator |
| **Collecting patient names/phone numbers in the public flow** | Privacy risk, no benefit | Anonymous case IDs |

### 7.2 Product mistakes to avoid

* ❌ Showing a single green "in stock" boolean. Show **product, usable vials, expiry, freshness**.
* ❌ Displaying stock that hasn't been confirmed in days as if it's current.
* ❌ Recommending a transfer that drops the donor below its **minimum emergency reserve**.
* ❌ Recommending a transfer to a facility that **can't maintain the cold chain** for liquid antivenom.
* ❌ Giving dosage advice. Link to the official national guideline instead.
* ❌ Presenting simulated stock as real in the demo. **Label it every time.**
* ❌ Quoting forecasts as exact numbers. Always show a **range** (P10–P90).
* ❌ Using reported HMIS counts as "the burden" without stating they're a large undercount.
* ❌ Quoting the heat-death (546,000) or AMR (1.91 million by 2050) figures in this pitch. They're unverified and unrelated; leave them out.

---

## 8. Data Model

### 8.1 Entity-relationship diagram

```mermaid
erDiagram
    FACILITY ||--o{ BATCH_STOCK : holds
    PRODUCT ||--o{ BATCH : "is made as"
    BATCH ||--o{ BATCH_STOCK : "located at"
    FACILITY ||--o{ STOCK_EVENT : records
    BATCH ||--o{ STOCK_EVENT : affects
    FACILITY ||--o{ TRANSFER : sends
    FACILITY ||--o{ TRANSFER : receives
    FACILITY ||--o{ CASE_RECORD : treats
    CASE_RECORD ||--o{ DOSE : receives
    BATCH ||--o{ DOSE : "used in"
    FACILITY ||--o{ TEMP_READING : logs
    DISTRICT ||--o{ FACILITY : contains
    DISTRICT ||--o{ FORECAST : "has"
    USER }o--|| FACILITY : "works at"
    FACILITY ||--o{ ALERT : triggers

    FACILITY {
        uuid id
        string name
        string type
        string district_code
        geometry location
        bool cold_chain_2_8C
        bool has_ventilator
        bool has_dialysis
        bool has_blood_bank
        int min_reserve_vials
        string phone
        string hours
    }
    PRODUCT {
        uuid id
        string name
        string manufacturer
        string valency
        string target_species
        string formulation
        string storage_req
    }
    BATCH {
        uuid id
        uuid product_id
        string lot_number
        date expiry_date
        string gs1_gtin
    }
    BATCH_STOCK {
        uuid facility_id
        uuid batch_id
        int qty_usable
        int qty_reserved
        int qty_quarantined
        timestamp last_verified_at
        string data_source
    }
    STOCK_EVENT {
        uuid id
        string event_type
        int qty_delta
        string channel
        string raw_message
        uuid reported_by
        timestamp occurred_at
        string data_source
    }
    TRANSFER {
        uuid id
        int qty
        string reason
        string status
        uuid approved_by
        timestamp requested_at
        timestamp received_at
    }
    CASE_RECORD {
        uuid id
        string district_code
        timestamp bite_time
        timestamp arrival_time
        string syndrome
        string severity
        string outcome
    }
    DOSE {
        uuid case_id
        uuid batch_id
        int vials
        bool adverse_reaction
    }
    FORECAST {
        string district_code
        date period
        float bites_p10
        float bites_p50
        float bites_p90
        float deaths_p50
        float vials_p50
        float vials_p90
        string model_version
    }
```

### 8.2 Key tables (SQL sketch)

```sql
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE district (
  code        TEXT PRIMARY KEY,          -- e.g. 'NP-KAI'
  name        TEXT NOT NULL,
  province    TEXT NOT NULL,
  geom        GEOMETRY(MultiPolygon, 4326),
  population  INT
);

CREATE TABLE facility (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name              TEXT NOT NULL,
  type              TEXT CHECK (type IN ('central_store','provincial_store','hospital','stc','phc','health_post')),
  district_code     TEXT REFERENCES district(code),
  location          GEOGRAPHY(Point, 4326) NOT NULL,
  cold_chain_2_8c   BOOLEAN DEFAULT FALSE,
  has_ventilator    BOOLEAN DEFAULT FALSE,
  has_dialysis      BOOLEAN DEFAULT FALSE,
  min_reserve_vials INT DEFAULT 10,
  phone             TEXT,
  is_active         BOOLEAN DEFAULT TRUE
);
CREATE INDEX facility_loc_gix ON facility USING GIST (location);

CREATE TABLE product (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name           TEXT NOT NULL,
  manufacturer   TEXT,
  valency        TEXT CHECK (valency IN ('polyvalent','monovalent')),
  target_species TEXT[],                 -- {'Daboia russelii','Naja naja','Bungarus caeruleus','Echis carinatus'}
  formulation    TEXT CHECK (formulation IN ('lyophilised','liquid')),
  storage_min_c  NUMERIC, storage_max_c NUMERIC
);

CREATE TABLE batch (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  product_id  UUID REFERENCES product(id),
  lot_number  TEXT NOT NULL,
  expiry_date DATE NOT NULL,
  UNIQUE (product_id, lot_number)
);

-- Append-only ledger: the single source of truth
CREATE TABLE stock_event (
  id           BIGSERIAL PRIMARY KEY,
  facility_id  UUID REFERENCES facility(id),
  batch_id     UUID REFERENCES batch(id),         -- nullable for quick "AV 12" counts
  event_type   TEXT CHECK (event_type IN
               ('count','receive','use','transfer_out','transfer_in',
                'reserve','release','quarantine','expire','waste','adjust','undo')),
  qty_delta    INT,                               -- for 'count', store absolute in qty_absolute
  qty_absolute INT,
  channel      TEXT CHECK (channel IN ('sms','ussd','pwa','web','api','sensor')),
  raw_message  TEXT,
  reported_by  UUID,
  occurred_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  idempotency_key TEXT UNIQUE,                    -- SMS gateway message id
  data_source  TEXT NOT NULL DEFAULT 'real' CHECK (data_source IN ('real','simulated'))
);
CREATE INDEX ON stock_event (facility_id, occurred_at DESC);

-- Materialised current state (refreshed by trigger or job)
CREATE MATERIALIZED VIEW current_stock AS
SELECT facility_id, batch_id,
       SUM(...) AS qty_usable,          -- computed from ledger
       MAX(occurred_at) AS last_verified_at
FROM stock_event GROUP BY facility_id, batch_id;
```

### 8.3 Status enums

* **Batch status at a facility:** `usable → reserved → in_transit → administered | expired | quarantined | wasted`
* **Transfer status:** `proposed → approved → dispatched → received | cancelled | failed`
* **Freshness badge:** `verified (<24h) | recent (24–72h) | stale (>72h) | unknown`

---

## 9. Module 1 — SMS / USSD Stock Reporting

### 9.1 SMS grammar (deterministic, forgiving)

| Command | Meaning | Example |
|---|---|---|
| `AV <qty>` | Absolute count of facility's default product | `AV 12` |
| `AV <qty> <PROD>` | Count of a specific product code | `AV 12 PSV` |
| `RECV <qty> <LOT> EXP <MMYY>` | Received a batch | `RECV 40 B2311 EXP 0927` |
| `USED <qty> [<LOT>]` | Vials administered | `USED 4` |
| `OUT <qty> TO <FAC_CODE>` | Transfer out | `OUT 10 TO KAI-07` |
| `TEMP OK` / `TEMP FAIL` | Cold-chain check | `TEMP FAIL` → auto-quarantine liquid stock |
| `NEED <qty>` | Emergency request | `NEED 20` |
| `STATUS` | Reply with current recorded stock | `STATUS` |
| `UNDO` | Reverse last event from this phone (within 30 min) | `UNDO` |
| `SNAKE <place>` | **Public**: nearest verified stock | `SNAKE Tikapur` |
| `HELP` | Command list | `HELP` |

**Robustness rules**

* Case-insensitive; tolerate extra words (`AV 12 vials`, `av:12`, `ASV 12`, `antivenom 12`).
* Normalise **Devanagari numerals** (`१२` → `12`) and common Nepali keywords (`एभी`, `बिष`, `प्रयोग`).
* Reject implausible values (e.g. > 2× facility's historical max) → ask for confirmation: *"You sent 120. Reply YES to confirm or send the correct number."*
* Every accepted message gets a **confirmation reply with the recorded value** and `UNDO` instructions.
* Unknown sender → no stock change; message queued for admin review.
* Idempotency on gateway message ID (gateways retry).

### 9.2 Parser implementation sketch

```python
import re
from dataclasses import dataclass

DEVANAGARI = str.maketrans("०१२३४५६७८९", "0123456789")
ALIASES = {"ASV": "AV", "ANTIVENOM": "AV", "एभी": "AV", "बिष": "AV"}

@dataclass
class Parsed:
    command: str
    qty: int | None = None
    product: str | None = None
    lot: str | None = None
    expiry: str | None = None   # MMYY

PATTERNS = [
    ("AV",   re.compile(r"^AV\W*(?P<qty>\d{1,4})(?:\s*VIALS?)?(?:\s+(?P<product>[A-Z]{2,5}))?$")),
    ("RECV", re.compile(r"^RECV\s+(?P<qty>\d{1,4})\s+(?P<lot>[A-Z0-9-]+)\s+EXP\s+(?P<expiry>\d{4})$")),
    ("USED", re.compile(r"^USED\s+(?P<qty>\d{1,3})(?:\s+(?P<lot>[A-Z0-9-]+))?$")),
    ("NEED", re.compile(r"^NEED\s+(?P<qty>\d{1,4})$")),
    ("TEMP", re.compile(r"^TEMP\s+(?P<product>OK|FAIL)$")),
]

def normalise(text: str) -> str:
    t = text.translate(DEVANAGARI).upper().strip()
    for k, v in ALIASES.items():
        t = t.replace(k, v)
    return re.sub(r"\s+", " ", t)

def parse(text: str) -> Parsed | None:
    t = normalise(text)
    for cmd, rx in PATTERNS:
        if m := rx.match(t):
            d = m.groupdict()
            return Parsed(cmd, int(d["qty"]) if d.get("qty") else None,
                          d.get("product"), d.get("lot"), d.get("expiry"))
    return None   # -> reply with HELP text, log for grammar improvement
```

### 9.3 USSD menu (for Africa / where available)

```
*123*55#
1. Report stock count
2. Report vials used
3. Received new batch
4. Emergency: request vials
5. Find antivenom near me
```

### 9.4 Reminders (drive freshness)

* **Daily 08:00 SMS** during high season (configurable by forecast: when district forecast > threshold): *"Bish: please send today's antivenom count, e.g. AV 12"*.
* Weekly off-season.
* Escalate to facility in-charge after 2 missed reports; show as **stale** on the map.

---

## 10. Module 2 — Inventory Ledger, Expiry & Cold Chain

### 10.1 Ledger rules

* **Never update stock in place.** Insert an event; derive current stock.
* `count` events (absolute) reset the running balance; the delta vs. expected is logged as `adjust` → feeds **data-quality score**.
* **FEFO** (First-Expired-First-Out): when `USED 4` has no lot, deduct from earliest-expiring usable batch.

### 10.2 Expiry engine (daily job)

```
for each batch_stock with qty_usable > 0:
    days_left = expiry_date - today
    expected_use_before_expiry = forecast_vial_demand(facility, today → expiry_date)
    surplus_at_risk = max(0, qty_usable - expected_use_before_expiry - min_reserve)
    if days_left in {90, 60, 30} or surplus_at_risk > 0 and days_left < 120:
        raise EXPIRY_RISK alert; send to Redistribution Engine as "supply candidate"
    if days_left <= 0:
        auto-move to status 'expired' (quarantined, NOT destroyed — destruction needs authorisation)
```

> [!NOTE]
> WHO notes properly stored antivenom may retain activity beyond labelled expiry, but routine use of expired product is a regulatory decision. Bish **flags** expired stock separately ("expired — regulator decision required") and never counts it as usable.

### 10.3 Cold chain

| Formulation | Required | Bish behaviour |
|---|---|---|
| Liquid | 2–8 °C, never frozen | Only route to facilities with `cold_chain_2_8c = true`; `TEMP FAIL` or logger breach → auto-quarantine pending review |
| Lyophilised | < 25 °C | Can route to more facilities; warn in hot pre-monsoon months if no AC/fridge |

* Optional IoT: cheap BLE/GSM temperature loggers (e.g. existing vaccine cold-chain loggers such as those used by EPI programmes) push readings to `/api/v1/temperature`.
* Reuse the **vaccine cold chain** (EPI fridges) — most districts already have one.

---

## 11. Module 3 — Emergency Antivenom Locator

### 11.1 Inputs

GPS (web), or place name (SMS/IVR) → gazetteer lookup (palika/ward/village → coordinates). Optional: syndrome hint (e.g. "can't breathe" → prefer facilities with ventilator), but **never block** the result on it.

### 11.2 Eligibility filter

A facility is shown as **"Has antivenom"** only if:

* `usable_vials (non-expired, non-quarantined, non-reserved) ≥ min_initial_course` (configurable, from national guideline)
* product covers the region's medically important species
* freshness ≤ 72 h (otherwise shown separately as *"may have stock — unconfirmed, call first"*)
* facility currently open / 24 h

### 11.3 Ranking score

$$
\text{score} = \text{ETA}_{\text{min}} \times \big(1 + \alpha \cdot \text{staleness}\big) + \beta \cdot \mathbb{1}[\text{lacks critical capability}]
$$

* `staleness` = hours since last verification / 72 (capped at 1)
* `α ≈ 0.5`, `β ≈ 30 min` penalty if a likely neurotoxic case and the facility has no ventilator / referral
* Show **top 3** + the **nearest facility of any kind** (for stabilisation and referral) — clearly labelled.

### 11.4 Output (web)

```
🟢 Bharatpur Hospital — 18 min by road
   24 vials Polyvalent ASV · verified 2 h ago · ventilator ✔
   [Call 056-xxxxxx]  [Directions]

🟡 Ratnanagar PHC — 26 min · 6 vials · verified 30 h ago — call to confirm

⚪ Nearest health post (no antivenom): Khairahani HP — 7 min — stabilise & refer
```

**Always shown below the results:** first aid DOs and DON'Ts (keep still, immobilise the limb, remove rings and tight items, go to hospital fast; **no** tourniquet, cutting, sucking, ice, herbal remedies, or waiting for a traditional healer).

### 11.5 Output (SMS, ≤ 160 chars)

```
BISH: Bharatpur Hosp 18min 24 vials (2h ago) 056xxxxxx. Ratnanagar PHC 26min 6 vials. No tourniquet, no cutting. Go now.
```

---

## 12. Module 4 — Redistribution Engine ("Smart Reverse Pooling")

Nepal already does reverse pooling by phone. Bish makes it **data-driven, fast, and auditable**.

### 12.1 Three modes

| Mode | Trigger | Horizon | Goal |
|---|---|---|---|
| **Emergency** | `NEED 20` or locator shows zero stock in an area | Minutes–hours | Get vials to a patient fast |
| **Expiry prevention** | Batch with surplus-at-risk < 120 days | Weeks | Use it before it expires |
| **Pre-season rebalancing** | Forecast (Apr–May for the Jun–Sep monsoon) | Months | Position stock before the spike |

### 12.2 V1: rule-based (hackathon)

```
EMERGENCY(request at facility R, qty q, product p):
  candidates = facilities F where
      compatible(F.product, p)
      AND F.usable - F.min_reserve >= 1
      AND cold_chain_ok(F → R, p.formulation)
      AND freshness(F) <= 72h
  sort candidates by road_time(F, R), then by earliest expiry (send near-expiry first)
  allocate greedily until q is met
  create soft RESERVATION (expires after 60 min unless confirmed)
  notify donor in-charge by SMS: "Bish: send 10 vials PSV to KAI-07. Reply OK 4821 to confirm."

EXPIRY_PREVENTION:
  supply = batches with surplus_at_risk > 0
  demand = facilities with forecast_vials_P90(next 90d) - usable > 0
  match supply → demand by min road time, never violating min_reserve or cold chain
```

### 12.3 V2: optimisation (pilot)

Formulate as a **min-cost flow / MILP** (OR-Tools):

* **Decision:** $x_{ij}^{b}$ = vials of batch $b$ moved from facility $i$ to $j$
* **Minimise:**

$$
\sum_{i,j,b} c_{ij}\,x_{ij}^{b} \;+\; \lambda_{\text{short}} \sum_j \text{shortfall}_j \;+\; \lambda_{\text{exp}} \sum_{b} \text{expected\_expired}_b
$$

* **Constraints:** stock after move ≥ `min_reserve_i`; cold chain compatibility; product compatibility; vehicle/courier capacity; approval hierarchy; no cross-border moves.
* `shortfall_j` uses **P90 forecast demand** (plan for a bad season, not an average one).

### 12.4 Approval workflow

```mermaid
stateDiagram-v2
    [*] --> Proposed: engine or NEED request
    Proposed --> Approved: provincial officer / in-charge
    Proposed --> Cancelled
    Approved --> Dispatched: donor confirms by SMS
    Dispatched --> Received: receiver sends RECV
    Dispatched --> Failed: timeout or cold-chain breach
    Received --> [*]
    Failed --> Proposed: re-plan
```

* Emergency transfers inside a district can be **pre-authorised** (policy setting) to cut approval delay.
* Every step is written to the audit log.

---

## 13. Module 5 — Forecasting & Burden Atlas (XGBoost)

This module answers two questions:

1. **Where are snakebite poisoning and death rates highest right now?** (Burden Atlas: descriptive)
2. **Where and when will bites spike next, and how many vials will be needed?** (Forecast: predictive)

### 13.1 Targets

| Target | Unit | Type |
|---|---|---|
| `bites` | count per district per month | Primary, count |
| `envenomings` | count (where recorded) | Secondary |
| `deaths` | count per district per month (often sparse → model annually or pool) | Secondary |
| `vials_used` | count per facility per month (from Bish ledger once live) | Supply target |
| Derived | **incidence rate** per 100,000; **mortality rate** per 100,000; **case fatality rate (CFR)** = deaths / bites | Atlas metrics |

### 13.2 Spatial & temporal units

* **V1:** 77 districts × month (Nepal), matching HMIS reporting.
* **V2:** palika (753 local levels) or H3 hexagons (resolution 6–7) using WorldPop + land cover downscaling.
* **Global mode:** admin-2 units for any tropical country; same pipeline, different data adapters.

### 13.3 Feature engineering

| Group | Features | Notes |
|---|---|---|
| Seasonality | `month_sin`, `month_cos`, `is_monsoon`, `weeks_since_monsoon_onset` | Monsoon onset from CHIRPS (first pentad crossing threshold) |
| Rainfall | total rain (t, t−1, t−2), 30/60/90-day cumulative, rainy days, anomaly vs. 20-year mean | **Lagged:** rain → flooding & rodents → snakes |
| Temperature | mean/max/min (t, t−1), degree-days above 20 °C, humidity | Snakes are ectotherms; activity rises with warmth |
| Agriculture | paddy transplanting flag, harvest flag, % cropland, % agricultural workforce, NDVI (t, t−1) | **Human exposure**: barefoot field work at night/dawn |
| Flooding | flood-extent fraction, GloFAS discharge anomaly | Floods drive snakes into houses |
| Geography | mean elevation, % Terai, % forest, distance to India border | Elevation is a strong risk separator in Nepal |
| Demography | population, rural %, housing type (mud floor %), sleeping-on-floor proxy | Krait bites happen at night on floors |
| Access | median travel time to nearest STC, # STCs per 100k | Strongly drives **deaths**, less so bites |
| History | bites (t−12), 3-year same-month mean, district target encoding (from training folds only) | Avoid leakage |
| Species | modelled habitat suitability for Russell's viper, common krait, cobra, saw-scaled viper | From published SDMs |
| Supply (later) | stockout days last month | Predicts deaths and transfers |

### 13.4 Models

| Model | Role |
|---|---|
| Seasonal naive (same month last year) | **Baseline 1**: must beat this |
| Poisson / Negative Binomial GLM with offset `log(population)` | **Baseline 2**: interpretable, honest |
| **XGBoost**, `objective="count:poisson"` (or `reg:tweedie` if many zeros) with `base_margin = log(population)` | **Main point forecast** (P50) |
| **XGBoost quantile**, `objective="reg:quantileerror"`, `quantile_alpha=[0.1, 0.5, 0.9]` (XGBoost ≥ 2.0) | Uncertainty band → safety stock |
| Optional: hierarchical reconciliation (district → province → national) | Forecasts add up consistently |

```python
import xgboost as xgb
import numpy as np

params_point = dict(
    objective="count:poisson",
    eta=0.05, max_depth=5, min_child_weight=5,
    subsample=0.8, colsample_bytree=0.8,
    reg_lambda=1.0, max_delta_step=0.7,      # stabilises Poisson
    eval_metric="poisson-nloglik",
)
dtrain = xgb.DMatrix(X_train, label=y_train, base_margin=np.log(pop_train))
model = xgb.train(params_point, dtrain, num_boost_round=2000,
                  evals=[(dval, "val")], early_stopping_rounds=100)

params_q = dict(objective="reg:quantileerror",
                quantile_alpha=np.array([0.1, 0.5, 0.9]),
                eta=0.05, max_depth=5, tree_method="hist")
```

### 13.5 Validation (do this right; judges notice)

* **Rolling-origin time-series CV:** train ≤ year *Y*, test year *Y+1*, slide forward.
* **Spatial block CV:** leave-one-province-out → proves it generalises to districts with no history (key for "works anywhere in the tropics").
* **Metrics:** MAE, RMSE, Poisson deviance, **MASE vs. seasonal naive**, P10–P90 **interval coverage** (target ≈ 80%), peak-month hit rate (did we predict the right peak month?).
* **Explainability:** SHAP summary + per-district waterfall: *"Kailali July forecast is high mainly because of 60-day rainfall (+38%), paddy transplanting (+22%), low elevation (+15%)."*
* **Hyperparameter tuning:** Optuna with the time-series CV objective (not random K-fold).

### 13.6 Handling under-reporting (critical honesty layer)

Reported data ≠ real burden (Nepal 2000: ~8.5× bite undercount and ~18× death undercount in one region).

* Model **reported** counts with XGBoost (that's what the data supports).
* Produce **estimated true burden** = reported × under-reporting factor $u_d$, where $u_d$ comes from:
  * community-survey vs. HMIS ratios where available (eastern Nepal study, Terai burden study),
  * a simple model of $u_d$ using access time and % deaths outside facilities (pilot stage),
  * shown as a **range**, never a point.
* UI toggle: **Reported | Estimated true (range)** with a clear explanation.

### 13.7 From bites → vials → stock targets

$$
\mathbb{E}[\text{vials}_{d,t}] = \widehat{\text{bites}}_{d,t} \times p_{\text{envenomed}} \times p_{\text{presents to facility}} \times \bar{v}_{\text{per treated case}}
$$

* All parameters **configurable**, sourced from the national guideline and local hospital records. Don't hard-code clinical dose numbers.
* Once Bish has ledger data, train a **direct `vials_used` model** per facility and blend.

**Safety stock & reorder point** (per facility, per product):

$$
SS = z \cdot \sigma_d \cdot \sqrt{LT}, \qquad ROP = \bar{d}\cdot LT + SS
$$

* `LT` = replenishment lead time (Nepal 2026: > 2 weeks after supplier delivery → use realistic LT, e.g. 3–4 weeks).
* `z` = 1.65 (95% service level) for STCs; higher for referral hospitals.
* Alternatively use the **P90 quantile forecast over LT** directly as the stock target (simpler to explain).

### 13.8 Burden Atlas ("which places have the highest rates")

Outputs, per district (and per palika later):

| Metric | Formula | Why |
|---|---|---|
| Bite incidence | bites / population × 100,000 | Fair comparison across sizes |
| Mortality rate | deaths / population × 100,000 | Where people die |
| **Case fatality rate** | deaths / bites | **Access failure signal**: high CFR = treatment not reaching people |
| Estimated true burden | reported × $u_d$ (range) | Correct for undercount |
| Hotspots | **Getis-Ord Gi\*** / Local Moran's I (PySAL) | Statistically significant clusters, not noise |
| Coverage gap | % population > 4–6 h from verified stock | WHO access target |
| Stock coverage | current usable vials / P50 vial demand next 90 days | Supply readiness |
| **Priority index** | weighted: forecast P90 demand × (1 − stock coverage) × CFR × population | Single ranking for supply officers |

**Expected pattern in Nepal (from the literature, to be confirmed by your data):** the burden concentrates in the **Terai lowland districts**, e.g. Jhapa, Morang, Sunsari, Saptari, Siraha, Dhanusha, Mahottari, Sarlahi, Rautahat, Bara, Parsa, Chitwan, Nawalparasi, Rupandehi, Kapilvastu, Dang, Banke, Bardiya, Kailali and Kanchanpur, peaking **June–September** (monsoon + paddy transplanting). Climate change is reportedly pushing bites into **hill districts** too, so watch for anomalies there. *Don't publish a ranking from this list. Compute it from the data.*

**Global layer (for the "works anywhere in the tropics" story):** South Asia (India carries the largest share of global deaths) and sub-Saharan Africa (≈45% of global envenomings and deaths per the 2025 PLOS Medicine study). Use the WHO Snakebite Information & Data Platform and the 2025 study's geostatistical estimates as the country-level layer.

### 13.9 Forecast pipeline & cadence

```mermaid
flowchart LR
    A["Ingest monthly: HMIS, CHIRPS, ERA5, NDVI"] --> B["Aggregate rasters to district - zonal stats"]
    B --> C["Feature table - district x month"]
    C --> D["Train / retrain - quarterly"]
    D --> E["Validate vs baselines - gate: must beat seasonal naive"]
    E -->|pass| F["Predict next 1-6 months: P10, P50, P90"]
    E -->|fail| G["Keep previous model + alert"]
    F --> H["Vial demand + safety stock"]
    H --> I["Write FORECAST table"]
    I --> J["Dashboard, Atlas, Redistribution engine"]
```

* **Monthly** prediction refresh (new rainfall data); **quarterly** retrain; **pre-season report** auto-generated each April.
* **Drift monitoring:** compare forecast vs. actual monthly; alert if MASE > 1.2 for 2 consecutive months.
* **Seasonal climate outlooks** (e.g. South Asian Climate Outlook Forum monsoon outlook) can feed the 3–6-month horizon as scenario inputs ("above-normal monsoon" scenario).

---

## 14. Module 6 — Dashboards & Alerts

### 14.1 National / provincial control tower

* **Live map:** facilities colour-coded by usable vials vs. target (red/amber/green) and freshness (solid = verified, hollow = stale).
* **Forecast layer:** district choropleth of P50 bites next month + toggle for P90 / mortality / CFR / priority index.
* **Expiry-risk panel:** vials expiring by month × district; "NPR value at risk".
* **Redistribution inbox:** proposed moves with one-click approve.
* **Data-quality panel:** reporting rate, stale facilities, count discrepancies.
* **Audit trail:** full history per batch (received → stored → moved → administered/expired).

### 14.2 Facility view (PWA)

* Current stock by batch with expiry countdown.
* "Request emergency stock" button.
* Pending incoming/outgoing transfers.
* Barcode scan on receipt.
* Works offline; syncs when connected (IndexedDB + background sync).

### 14.3 Alert catalogue

| Alert | Trigger | Channel | Recipient |
|---|---|---|---|
| `STOCK_BELOW_RESERVE` | usable < min_reserve | SMS + dashboard | In-charge, provincial officer |
| `STOCKOUT` | usable = 0 | SMS (urgent) | Provincial + national |
| `EXPIRY_90/60/30` | days to expiry | SMS + email | In-charge, officer |
| `COLD_CHAIN_BREACH` | logger out of range / `TEMP FAIL` | SMS (urgent) | In-charge |
| `STALE_REPORT` | no update > 72 h (in season) | SMS reminder → escalation | Reporter → in-charge |
| `FORECAST_SURGE` | P50 next month > 1.5× current coverage | Dashboard + weekly digest | Provincial officer |
| `TRANSFER_TIMEOUT` | dispatched but not received in X h | SMS | Both facilities + officer |
| `ANOMALY` | implausible count / sudden drop | Dashboard | Data-quality reviewer |

Alert hygiene: de-duplicate, rate-limit, daily digest for non-urgent alerts. Alert fatigue kills adoption.

---

## 15. Clinical Triage & Bite Classification (Data Capture Only)

> [!IMPORTANT]
> This is a **structured case-record form for logistics, surveillance, and hospital preparation**, not a diagnostic or dosing tool. It must align with the EDCD national guideline, be reviewed by clinicians, and never delay treatment.

### 15.1 Fields

* **When/where:** GPS or district/palika, bite time, arrival time (→ *time-to-antivenom* KPI).
* **Snake:** optional photo, description, brought in Y/N. **Never delay treatment for identification.**
* **Clinical status:** airway, breathing, circulation, consciousness, bleeding, swelling, neurotoxic signs (ptosis, dysphagia, breathing difficulty).
* **Syndrome category:** no envenoming / local / neurotoxic / haemotoxic (coagulopathy) / renal / mixed.
* **Severity flag:** 🔴 red / 🟠 amber / 🟢 green (for dispatch and receiving-hospital preparation).
* **Treatment:** product, batch, vials used (auto-deducts stock), repeat doses, adverse reaction, ventilator/dialysis/blood products needed.
* **Outcome:** recovered / disability / referred / died / LAMA (left against medical advice).

### 15.2 Reference: what snakebite does

| Effect | What happens | Why speed matters |
|---|---|---|
| Local | Pain, swelling, blistering, tissue necrosis | Delay → permanent disability, amputation |
| Bleeding / coagulopathy | Bleeding gums, haematuria, internal bleeding, shock | Common with vipers |
| Neurotoxic | Ptosis, dysphagia, respiratory paralysis | Kraits, cobras; ventilation may be needed |
| Renal | Reduced urine, acute kidney injury | Fatal without timely care/dialysis |
| Shock / death | Cardiovascular collapse, respiratory failure | Antivenom + supportive care prevent or reverse much of this |

### 15.3 Medically important snakes (Nepal / South Asia)

| Group | Examples | Typical danger | Antivenom relevance |
|---|---|---|---|
| Elapids | Common cobra, common krait, banded krait | Neurotoxic paralysis | Lifesaving; respiratory support may be needed |
| Vipers | Russell's viper, saw-scaled viper, green pit vipers | Bleeding, AKI, shock | Central; blood products/dialysis may be needed. Note: Indian polyvalent may not cover all pit vipers |
| Sea snakes | (coastal countries) | Myotoxicity, AKI, paralysis | Specialised antivenom |
| Non-venomous | Many colubrids | Usually no envenoming | No antivenom; monitor |

Nepal's imported antivenom is **polyvalent against the "Big Four"**: Russell's viper, common cobra, common krait, saw-scaled viper ([EDCD](https://www.edcd.gov.np/uploads/resource/5dec92fc9e365.pdf)). Bish records **which product** each facility holds, because coverage is product-specific (e.g. banded krait and some pit vipers are not well covered by Big Four antivenom in parts of Nepal; verify with the EDCD guideline).

---

## 16. Data Trust: Making "In Stock" Actually Mean In Stock

The biggest failure mode is **false "in stock" data**. Defences:

| Layer | Mechanism |
|---|---|
| Freshness | Timestamp on every figure; badge decays from 🟢 to 🟡 to ⚪; stale stock never shown as "has antivenom" |
| Consistency | Expected balance (last count − used + received ± transfers) vs. new count → discrepancy logged |
| Cross-check | `USED` events vs. case records/dose entries; mismatches flagged |
| Physical counts | Monthly mandatory full count (barcode scan in PWA or SMS per batch) |
| Reporter accountability | Allow-listed phone numbers per facility; every change attributed |
| Anomaly detection | Robust z-score on daily deltas; IsolationForest later |
| Feedback loop | Public users can tap "They didn't have it" → triggers verification call/SMS |
| Facility reliability score | Reporting rate × discrepancy rate × feedback → shown to officers and used to down-rank in locator |

---

## 17. Security, Privacy & Regulation

### 17.1 Security

* RBAC: `public`, `reporter`, `facility_incharge`, `provincial_officer`, `national_admin`, `researcher`.
* Row-level security in Postgres (officers see their province; facilities see themselves + neighbours' summary).
* JWT with short expiry; MFA for admins; HTTPS everywhere; secrets in env/secret manager.
* SMS sender allow-list + per-facility PIN for sensitive commands (`OUT`, `UNDO`).
* Rate limiting on public locator and SMS (abuse, cost).
* Immutable audit log (append-only table, periodic hash-chain checkpoint for tamper evidence; no blockchain needed).
* Backups: daily encrypted snapshots, tested restore.

### 17.2 Privacy

* Data minimisation: no patient names in Bish; anonymous case IDs linked to the hospital's own record number only at facility level.
* Public data is **aggregate only** (facility stock, district rates).
* Research exports: de-identified, k-anonymity on small districts/months (suppress cells < 5).
* Comply with **Nepal's Individual Privacy Act 2075 (2018)** and health data guidelines; for other countries, the local equivalents (e.g. Nigeria NDPA, Kenya DPA, South Africa POPIA).

### 17.3 Regulation (Nepal)

* **Drug Act 1978** regulates production, distribution, import, export, storage, and use of medicines; **Department of Drug Administration (DDA)** handles registration and import/export recommendations.
* Import pathway: registered Nepali importer authorised by manufacturer → product/manufacturer registration with DDA → WHO-GMP evidence → import approval and quantity → customs, cold chain, QC, pharmacovigilance → batch traceability to facility.
* **Cross-border redistribution:** Bish **never** facilitates informal cross-border shipping. It offers a *request → route to national authority* workflow only.
* Integrate with **EDCD's National Guideline for Snakebite Management** and **Standards for Snakebite Treatment Centres**. Bish displays approved protocols, never its own.

---

## 18. Efficiency & Performance Playbook

### 18.1 Speed

| Technique | Where | Effect |
|---|---|---|
| **Precomputed travel-time matrix** (H3 res-7 cell → nearest 20 facilities) refreshed nightly | Locator | Sub-100 ms lookups, no live routing in emergencies |
| PostGIS GiST index + `ST_DWithin` pre-filter on geography | Locator | Avoid full scans |
| Materialised `current_stock` view refreshed on write (trigger) or every 1 min | All reads | Cheap reads, ledger stays append-only |
| Redis cache for locator results per H3 cell (TTL 5 min, invalidated on stock event) | Public traffic spikes | Survives monsoon-season traffic |
| Async SMS sending via queue with retries & exponential backoff | Alerts | API never blocks on gateway |
| Batch ML offline; serve forecasts from a table | Forecast | Zero inference latency in API |
| Static pre-rendered public pages + tiny JS bundle | Public locator | Loads on 2G/3G |
| Vector tiles (Protomaps PMTiles) + offline tile pack for Nepal | Maps | Works in low bandwidth, cheap hosting |

### 18.2 Cost

* One 4 vCPU / 8 GB VM runs API + Postgres + OSRM (Nepal extract is small) for a national pilot: tens of USD per month.
* SMS is the main variable cost: use **local gateways** (cheaper than international), keep replies ≤ 160 chars (1 segment; Devanagari uses UCS-2 = 70 chars per segment, so keep Nepali replies short or use Romanised Nepali).
* Ask telcos/MoHP for a **toll-free / zero-rated short code** (public-health precedent exists for health hotlines).

### 18.3 Reliability

* Idempotent SMS handling (gateway message ID as key).
* Graceful degradation: if routing service is down → fall back to straight-line distance **with a visible warning**; if DB read replica down → serve cached last-known results with timestamps.
* Health checks + uptime monitor; on-call phone tree during monsoon.
* **Manual fallback** documented: printed hotline list and phone tree if Bish is unavailable.

### 18.4 Adoption efficiency (the real bottleneck)

* Zero training needed for `AV 12`; one-page laminated card at each STC.
* Piggyback on existing monthly HMIS reporting (pre-fill DHIS2 forms from Bish data → *less* work for health workers, not more).
* Recognition: monthly "best reporting facility" shout-out from the provincial health office.

---

## 19. API Design

Base: `/api/v1` (OpenAPI auto-docs via FastAPI at `/docs`).

| Method | Path | Role | Purpose |
|---|---|---|---|
| `POST` | `/sms/inbound` | gateway | Webhook for incoming SMS |
| `GET` | `/locator?lat=&lon=&limit=3` | public | Nearest verified antivenom |
| `GET` | `/facilities/{id}/stock` | facility+ | Batch-level stock |
| `POST` | `/stock/events` | reporter+ | Record count/receive/use (PWA) |
| `POST` | `/stock/events/{id}/undo` | reporter+ | Undo |
| `POST` | `/transfers` | facility+ | Request / propose transfer |
| `POST` | `/transfers/{id}/approve` | officer | Approve |
| `POST` | `/transfers/{id}/receive` | facility | Confirm receipt |
| `GET` | `/redistribution/plan?province=&mode=` | officer | Engine recommendations |
| `GET` | `/forecast?district=&from=&to=` | officer+ | P10/P50/P90 bites, deaths, vials |
| `GET` | `/atlas?metric=incidence\|mortality\|cfr\|priority` | public (aggregate) | Burden atlas GeoJSON |
| `GET` | `/alerts` | role-scoped | Active alerts |
| `POST` | `/temperature` | sensor | Cold-chain readings |
| `POST` | `/cases` | facility | Anonymous case record |
| `GET` | `/audit/batch/{id}` | admin | Full chain of custody |

---

## 20. Repository Structure

```
bish/
├── README.md
├── docker-compose.yml          # api, db (postgis), redis, osrm, web
├── .env.example
├── api/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/               # config, auth, db, logging
│   │   ├── modules/
│   │   │   ├── sms/            # parser.py, gateways/{twilio,sparrow,africastalking}.py
│   │   │   ├── inventory/      # ledger, FEFO, expiry jobs
│   │   │   ├── coldchain/
│   │   │   ├── locator/        # ranking, travel-time cache
│   │   │   ├── redistribution/ # rules.py, optimizer.py (OR-Tools)
│   │   │   ├── forecast/       # read-only access to forecast tables
│   │   │   ├── alerts/
│   │   │   ├── cases/
│   │   │   └── audit/
│   │   └── jobs/               # scheduled tasks
│   ├── migrations/             # alembic
│   └── tests/                  # parser tests are the most important tests
├── ml/
│   ├── data/
│   │   ├── raw/                # HMIS exports, published figures (real)
│   │   ├── external/           # CHIRPS, ERA5, WorldPop, boundaries
│   │   └── processed/
│   ├── pipelines/
│   │   ├── ingest_hmis.py
│   │   ├── ingest_climate.py   # zonal stats per district
│   │   ├── build_features.py
│   │   ├── train.py            # XGBoost Poisson + quantile, time-series CV
│   │   ├── evaluate.py         # baselines, MASE, coverage, SHAP
│   │   ├── predict.py
│   │   ├── vial_demand.py
│   │   └── hotspots.py         # PySAL Gi*
│   ├── notebooks/
│   └── models/                 # versioned artefacts + metadata.json
├── simulator/
│   ├── generate_stock.py       # SIMULATED stock & SMS traffic
│   └── replay_sms.py
├── web/
│   ├── public-locator/         # PWA, minimal JS
│   └── dashboard/              # Next.js admin control tower
├── routing/
│   └── osrm/                   # Nepal OSM extract + profile
└── docs/
    ├── BISH_ARCHITECTURE.md    # this file
    ├── sms-grammar.md
    ├── data-sources.md
    └── fact-check.md
```

---

## 21. Simulated Data Strategy (Honest Demo)

> [!WARNING]
> You don't have real stock data yet. **Every simulated value must be labelled in the UI** (badge: `SIMULATED`), stored with `data_source='simulated'`, and mentioned in the pitch. The bite forecast uses **real published district figures** where possible.

### 21.1 What's real vs. simulated in the demo

| Component | Demo data | Label |
|---|---|---|
| District boundaries, population | Real (official/WorldPop) | — |
| Facility locations (STCs) | Real where public (EDCD list / Health Facility Registry / OSM); else approximate | "Approx. location" if needed |
| Reported bites/deaths by district | **Real** published figures (HMIS/DoHS annual report/peer-reviewed) | Cite source on hover |
| Climate features | **Real** (CHIRPS, ERA5) | — |
| Stock levels, batches, expiry | **Simulated** | `SIMULATED` badge |
| SMS traffic | **Simulated** (replayed script) + live demo SMS from your phone | `SIMULATED` except your live message |
| Under-reporting factor | **Estimated** from published studies | "Estimate (range)" |

### 21.2 Simulator logic (make it realistic)

* Seed facility stock so that its national total roughly matches the **2026 reported ~1,269 vials** (gives the demo real-world grounding).
* Daily usage ~ Poisson(λ = forecast vials for that facility/day) → stock depletes faster in Terai during Jun–Sep.
* Random reporting gaps (10–20% stale facilities) to show freshness badges working.
* Mixed expiry dates, including some batches expiring in 30–90 days → expiry alerts fire.
* A scripted "stockout" at one Terai STC → demo the emergency redistribution.

---

## 22. Build Plan: Hackathon → Pilot → National

### 22.1 Hackathon MVP (24–48 h)

| Priority | Feature | Done when |
|---|---|---|
| P0 | SMS parser + inbound webhook (Twilio trial or simulator page) | `AV 12` from a real phone updates the map live |
| P0 | Postgres/PostGIS with facilities + simulated stock | — |
| P0 | Public locator (map + top 3 by travel time) with freshness badges | Works on a phone browser |
| P0 | XGBoost district × month forecast on real published figures + climate | Map choropleth + SHAP explanation for 1 district |
| P1 | Redistribution rules (emergency + expiry) | One-click "send 10 vials A→B" in dashboard |
| P1 | Burden Atlas: incidence, mortality, CFR, hotspot map | Toggle on map |
| P1 | Expiry alerts | Dashboard panel |
| P2 | Vial demand + safety stock | Coverage % per district |
| P2 | Nepali UI strings | Locator in Nepali |

**Suggested team split (4 people):** (1) SMS + backend ledger, (2) map/locator front end, (3) ML forecast + atlas, (4) redistribution + dashboard + pitch deck.

### 22.2 Pilot (3–6 months): one province (Madhesh or Lumbini, 10–30 STCs)

1. Partnerships: EDCD, Provincial Health Directorate & Supply Centre, DDA, 2–3 hospitals, a local SMS gateway.
2. Agree on the data standard (facility, product, batch, stock, transfer, case fields).
3. Admin dashboard + audit log in production.
4. Clinic PWA with barcode scanning + offline mode.
5. Train STC staff (30-min session + laminated card).
6. Forecast with HMIS monthly data; validate with provincial officers.
7. Public locator launch with ambulance (102) dispatch integration.
8. Evaluate (see §24) against the previous season.

### 22.3 National & multi-country

* All 7 provinces; DHIS2 integration (two-way).
* Optimisation-based redistribution; procurement forecasting for central purchase.
* Country adapters: Nigeria, Kenya, India state-level, Bangladesh, Myanmar, South Africa (2026 stockout context).
* Open-source core (digital public good, e.g. submit to the Digital Public Goods Alliance registry) and government-hosted instances.

---

## 23. Demo Script for Judges (≈ 3 minutes)

1. **Hook (20 s):** *"In 2000, Nepal's Ministry recorded 22 snakebite deaths. A community study in just one region counted 396. In August 2026, treatment centres ran out of antivenom at peak season while stock sat elsewhere."*
2. **Live SMS (30 s):** Send `AV 0` from a basic phone as "Kailali STC". The map turns red within seconds.
3. **Family view (40 s):** Open the locator on a phone near that STC. It skips the empty clinic and shows *"Tikapur Hospital, 34 min, 18 vials, verified 1 h ago"* with a call button and first-aid DON'Ts.
4. **Redistribution (30 s):** Dashboard proposes *"Move 12 vials from Dadeldhura (low risk, batch expiring in 58 days) → Kailali"*. Approve with one click; the donor gets an SMS.
5. **Forecast (40 s):** Choropleth for next July. Click Kailali to see P50/P90 bites, the SHAP drivers (rainfall, paddy transplanting, elevation), and *"current stock covers 38% of forecast need."*
6. **Honesty + scale (20 s):** *"Stock is simulated and labelled. Bite data and climate are real. The same pipeline works for any tropical country, starting with Nepal's Terai."*

---

## 24. Success Metrics & Evaluation

| Metric | Baseline source | Target (pilot) |
|---|---|---|
| **Median time bite → antivenom** | Hospital records, prior season | ↓ 30% |
| Stockout facility-days (STCs) in peak season | Supply centre records | ↓ 50% |
| Vials expired / wasted per year | Store records | ↓ 50% |
| % facilities with stock verified < 72 h (in season) | Bish | ≥ 85% |
| Transfers completed < 24 h (emergency) | Bish | ≥ 90% |
| Forecast MASE vs. seasonal naive | Back-test | < 0.9 |
| P10–P90 interval coverage | Back-test | 75–85% |
| % population within 4–6 h of verified stock | OSRM + WorldPop | ↑ |
| Case fatality rate in pilot districts | HMIS | ↓ (long-term, confounded; report carefully) |
| Locator "they didn't have it" reports | Bish feedback | < 5% of searches |

Evaluation design: before/after with comparison province (difference-in-differences), pre-registered with the provincial health office.

---

## 25. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| False "in stock" data | Freshness badges, batch-level counts, physical counts, consistency checks, user feedback, reliability score |
| Health workers stop reporting | Ultra-short SMS, reminders, HMIS pre-fill (saves them time), recognition, supervisor escalation |
| Privacy breach | Minimal data, anonymised cases, RBAC + RLS, encryption, audit |
| Digital divide | SMS/USSD/IVR, offline PWA, printed hotline fallback |
| Wrong clinical advice | No dosing; link only to approved guideline; clinician review of all content |
| Misuse / theft of vials | Batch serialisation, audit trail, PINs for outgoing transfers, government oversight |
| Cold-chain failure | Loggers, `TEMP FAIL`, auto-quarantine, route only to capable sites |
| Over-reliance on the app | Documented manual fallback and phone tree |
| Forecast wrong in an extreme year | Quantile bands, P90 planning, scenario inputs from seasonal outlooks, monthly re-forecast |
| Under-reported training data | Separate reported vs. estimated-true; calibrate with community studies |
| Regulatory complexity | Engage DDA/EDCD from day one; no cross-border features |
| Donor-facility pushback on transfers | Never breach min reserve; transparent rules; officer approval |
| Sustainability after hackathon | Government ownership, open source, low hosting cost, align with WHO 2030 strategy & NTD funding |

---

## 26. Future Extensions

* **WhatsApp / Viber bot** (higher uptake in some areas) alongside SMS.
* **IVR in Nepali, Maithili, Bhojpuri, Tharu** for low-literacy users.
* **Ambulance 102 integration:** dispatcher sees verified stock; ambulance routes to the right hospital first time.
* **Community volunteer network** ("snakebite rescuers"/FCHVs) for bite reporting → improves the under-reporting factor.
* **Motorbike/drone delivery** pilots for remote hills in emergency transfers.
* **Manufacturer & procurement feed:** expected deliveries visible in the forecast (pipeline stock).
* **Climate-change scenarios:** project bite risk shifts into hill districts under CMIP6 warming scenarios.
* **Species-coverage gap analysis:** where local species (e.g. pit vipers, banded krait) aren't covered by the stocked product → evidence for procurement of regional antivenoms.
* **GS1 DataMatrix scanning** for automatic batch/expiry capture.
* **FHIR / DHIS2 two-way sync** for national HMIS.
* **Open data portal** of aggregate, de-identified burden maps for researchers.
* **Multi-commodity mode:** the same engine for rabies vaccine/RIG, anti-diphtheria serum, oxytocin — any scarce, cold-chain, seasonal medicine.

---

## 27. Fact-Check Register (Verify Before Quoting)

| Claim | Status | Action |
|---|---|---|
| ~7,400 bites/day, 220–380 deaths/day | WHO page | ✅ Cite WHO |
| 1.8–2.7M envenomings, 81k–138k deaths, 400k disabilities | WHO / TRSTMH | ✅ |
| 274k–513k deaths/year (2025) | PLOS Medicine study (LSTM et al.), reported by SciTechDaily | ⚠️ Cite the **original PLOS Medicine paper** |
| South Africa 2026 stockout | Daily Maverick 2026-06-05 | ✅ Re-check that the link resolves |
| Nigeria 98% challenges | Guardian Nigeria | ⚠️ Check the sample (who was surveyed, n) before quoting |
| Nepal 2000: MoH 480/22 vs. community 4,078/396 | WHO fact sheet / PMC10517267 | ✅ |
| Nepal Terai 37,661 bites / 2,949 deaths / 200,799 DALYs | Lancet-group paper | ⚠️ Find exact citation (journal, year) |
| Nepal 2026: 1,269 vials (138/444/465) | Hamro Patro | ⚠️ Breakdown sums to 1,047; check the rest |
| Supply > 2 weeks to reach STCs | Kathmandu Post 2026-08-03 | ✅ |
| Antivenom AUD 347–2,320/ampoule | PMC8310140 | ✅ (Australian context; say so) |
| WHO shelf life 5 y lyophilised / 2–3 y liquid | WHO IRIS B4508 | ✅ |
| WHO 4–6 h access target | WHO | ⚠️ Confirm exact wording and document |
| Sub-Saharan Africa ≈ 45% of envenomings/deaths | 2025 PLOS Medicine study | ⚠️ Confirm in paper |
| **Heat deaths 546,000** | Unverified research note | ❌ **Do not use** |
| **AMR 1.91 million deaths by 2050** | Unverified research note | ❌ **Do not use** (not needed for this pitch anyway) |
| "No live shared map of antivenom stock exists" | Your Devpost/literature search | ⚠️ Phrase as "we found no…", not "none exists" |
| Name "Bish" free | Quick search found no snakebite product named Bish | ⚠️ Complete the checklist in §2.1 |

---

## 28. Glossary

| Term | Meaning |
|---|---|
| **ASV / AV** | Anti-snake venom / antivenom |
| **Polyvalent** | Antivenom raised against several species (Nepal: Big Four) |
| **Monovalent** | Antivenom against one species |
| **Big Four** | Russell's viper, common cobra, common krait, saw-scaled viper |
| **STC** | Snakebite Treatment Centre |
| **EDCD** | Epidemiology and Disease Control Division (Nepal) |
| **DDA** | Department of Drug Administration (Nepal) |
| **HMIS / DHIS2** | Health Management Information System / the open-source platform Nepal uses |
| **FEFO** | First-Expired-First-Out stock rotation |
| **Reverse pooling** | Moving existing stock from facilities with supply to those with shortages |
| **CFR** | Case fatality rate = deaths / cases |
| **DALY** | Disability-adjusted life year |
| **P10/P50/P90** | 10th/50th/90th percentile forecasts (low/median/high scenario) |
| **MASE** | Mean Absolute Scaled Error (< 1 = better than naive baseline) |
| **SHAP** | Method that explains each prediction by feature contributions |
| **Gi\*** | Getis-Ord hotspot statistic |
| **H3** | Uber's hexagonal spatial index |
| **OSRM** | Open Source Routing Machine (road travel times on OpenStreetMap) |
| **PWA** | Progressive Web App (installable, offline-capable website) |
| **USSD** | Menu-based mobile codes (e.g. `*123#`) that work on any phone |

---

> **Strongest framing:** Bish isn't just an app that shows antivenom. It's a **national antivenom supply-chain control tower**: real-time visibility from basic phones, expiry prevention, emergency redistribution, forecast-driven pre-positioning, and a public locator, built with government ownership from day one and aligned with WHO's goal of halving snakebite deaths and disability by 2030.
