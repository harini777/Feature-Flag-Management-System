# 🚩 FeatureFlow — Feature Flag Management & Release Control System

[![FastAPI](https://img.shields.io/badge/FastAPI-0.139.2-009688.svg?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61DAFB.svg?style=flat&logo=react&logoColor=black)](https://reactjs.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1.svg?style=flat&logo=postgresql&logoColor=white)](https://www.postgresql.org)
[![Redis](https://img.shields.io/badge/Redis-Cache-DC382D.svg?style=flat&logo=redis&logoColor=white)](https://redis.io)
[![Pytest](https://img.shields.io/badge/Pytest-9.1-0A9EDC.svg?style=flat&logo=pytest&logoColor=white)](https://pytest.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> A feature flag workspace for rolling out features gradually, testing targeting rules, and rolling back changes without redeploying.

---

## 📑 Table of Contents

- [Overview](#-overview)
- [Key Features](#-key-features)
- [Screenshots](#screenshots)
- [System Architecture](#-system-architecture)
- [Tech Stack](#-tech-stack)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
  - [Prerequisites](#prerequisites)
  - [Backend Setup (FastAPI + PostgreSQL + Redis)](#backend-setup)
  - [Frontend Setup (React)](#frontend-setup)
  - [Environment Variables](#environment-variables)
- [API Reference](#-api-reference)
  - [Flag Evaluation API](#flag-evaluation-api)
  - [Core REST Endpoints](#core-rest-endpoints)
- [Evaluation Engine & Targeting Rules](#-evaluation-engine--targeting-rules)
- [Running Tests](#-running-tests)
- [Contributing & License](#-contributing--license)

---

## 🌟 Overview

Releasing code directly to 100% of users introduces high blast-radius risks. **FeatureFlow** empowers engineering and product teams to:
- **Decouple Deployments from Releases**: Ship code anytime; turn features on when ready.
- **Canary & Percentage Rollouts**: Roll out features to 5%, 25%, 50%, or 100% of traffic using deterministic bucketing.
- **Targeted Segmentation**: Serve features specifically to internal testers, VIP tiers, beta groups, or geographical regions.
- **Redis-backed Evaluation**: Cache flag configuration and evaluate targeting against each request.
- **Audit Trails & Governance**: Track who changed what, when, and maintain full flag version history for rollback safety.

---

## 🚀 Key Features

| Feature | Description |
|---|---|
| **Boolean Flags & Percentage Rollouts** | Toggle features on/off instantly or ramp up percentage rollouts dynamically. |
| **Advanced Targeting Engine** | Evaluate rules based on `user_id`, `group_name`, and custom attributes (`country`, `subscription_tier`, `role`, etc.). |
| **Comprehensive Operator Library** | Supports `=`, `!=`, `contains`, `starts_with`, `ends_with`, `in`, and `not_in`. |
| **Multi-Environment Support** | Isolated flags, rules, and states across `Development`, `Staging`, and `Production`. |
| **Flag Configuration Cache** | Cache flag configuration by environment and flag key, with invalidation on flag and rule changes. |
| **Real-Time Evaluation Analytics** | Track hourly evaluation counts per flag and environment with Recharts visualizations. |
| **Audit Logs & Version History** | Audit flag, rule, and environment changes and roll back flags to recorded snapshots. |
| **React Dashboard** | Responsive workspace with system, light, and dark themes, flag filters, and editors. |

## Screenshots

### Landing page

Select Basic or Pro in the sample flag demo to see how a plan-based rule changes access.

![Landing page with Pro selected and the sample priority support flag on](docs/screenshots/landing.png)

### Flag workspace

Filter flags by status and see which ones have targeting rules or percentage rollouts.

![Staging flag list with status filters and a 25% rollout](docs/screenshots/flags.png)

### Flag details

Use **Who sees this?** to check a sample user against a flag's targeting rules.

![Priority support flag showing a Pro plan rule and a matching evaluation](docs/screenshots/flag-detail.png)

---

## 🏛 System Architecture

```mermaid
flowchart TD
    ClientApp[Client Applications / SDKs] -->|POST /evaluate| API[FastAPI Gateway]
    BrowserUser[Engineering & Product Dashboard] -->|Admin CRUD| WebUI[React Frontend]
    WebUI -->|REST API| API

    subgraph Evaluation & Control Layer
        API --> Engine[Evaluation Engine]
        Engine -->|1. Check Cache| Redis[(Redis Cache)]
        Engine -->|2. Fallback Query| DB[(PostgreSQL DB)]
        Engine -->|3. Record Analytics| Redis
    end

    subgraph Data Persistence
        DB --> Flags[Flags & Versions]
        DB --> Rules[Targeting Rules]
        DB --> Envs[Environments]
        DB --> Audits[Audit Logs]
    end
```

### Evaluation Lifecycle

1. Call `POST /evaluate` with `flag_key`, `environment_name`, and optional `user_context`.
2. The evaluator loads flag configuration and rules from Redis. On a cache miss, it loads them from PostgreSQL and caches them for 60 seconds. A cache hit needs no PostgreSQL query.
3. The evaluator applies targeting to the current request. Flag and rule writes and environment renames or deletions invalidate affected cache entries.
4. Successful evaluations increment the hourly counter for that flag and environment.

---

## 🛠 Tech Stack

### Backend
- **Framework**: [FastAPI](https://fastapi.tiangolo.com/) (Python 3.13)
- **ORM & Database**: [SQLAlchemy 2.0](https://www.sqlalchemy.org/) + [PostgreSQL](https://www.postgresql.org/)
- **Migrations**: [Alembic](https://alembic.sqlalchemy.org/)
- **Caching & Analytics**: [Redis](https://redis.io/)
- **Validation**: [Pydantic v2](https://docs.pydantic.dev/)
- **ASGI Server**: [Uvicorn](https://www.uvicorn.org/)
- **Testing**: [Pytest 9](https://docs.pytest.org/) with unit tests and API tests using SQLite and fakeredis

### Frontend
- **Framework**: [React 18](https://reactjs.org/) (Create React App)
- **Routing**: React Router v6
- **Data Visualization**: [Recharts](https://recharts.org/)
- **Styling**: Vanilla CSS (Responsive Design System)
- **Icons**: [Font Awesome](https://fontawesome.com/)

---

## 📂 Project Structure

```text
Feature-Flag-Management-System/
├── alembic/versions/             # PostgreSQL migrations
├── app/
│   ├── api/                      # Authentication, admin, and evaluation routes
│   ├── cache/                    # Redis connection
│   ├── database/                 # SQLAlchemy setup and environment config
│   ├── models/                   # Flags, rules, versions, accounts, and audit records
│   ├── schemas/                  # Pydantic request validation
│   ├── services/                 # Evaluation, rollout bucketing, and authentication
│   └── main.py                   # FastAPI application
├── frontend/
│   ├── public/                   # HTML template
│   ├── src/
│   │   ├── components/           # Shared controls, editors, tester, and version history
│   │   ├── context/              # Theme, notifications, and workspace data
│   │   ├── pages/                # Landing, access, flags, environments, targeting, analytics, audit, and settings
│   │   └── api.js                # Axios client and bearer-token handling
│   └── .env.example              # Public frontend configuration template
├── docs/
│   ├── database_schema.md
│   └── screenshots/             # Landing page, flag list, and flag details
├── scripts/benchmark_evaluation.py
├── tests/                        # API and evaluation engine tests
├── .env.example                  # Backend configuration template
└── requirements.txt              # Python dependencies
```

---

## 🏁 Getting Started

### Prerequisites

Ensure the following are installed on your machine:
- **Python 3.10+**
- **Node.js 18+** & **npm**
- **PostgreSQL 14+**
- **Redis Server**

---

### Backend Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/harini777/Feature-Flag-Management-System.git
   cd Feature-Flag-Management-System
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up Environment Variables**:
   Copy `.env.example` to `.env` and fill in your credentials:
   ```bash
   cp .env.example .env
   ```
   Edit `.env`:
   ```ini
   DATABASE_URL=postgresql://postgres:your_password@localhost:5432/feature_flag_db
   REDIS_HOST=localhost
   REDIS_PORT=6379
   REDIS_DB=0
   JWT_SECRET=
   EVALUATION_API_KEY=
   REGISTRATION_KEY=
   CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
   ```

   Generate a different value for each of the three auth settings with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Keep the JWT secret on the backend. Share the registration key with workspace operators and the evaluation key with applications that evaluate flags.

   Use `CORS_ORIGINS` for the comma-separated browser origins allowed to call the API. Keep the populated `.env` files and Redis persistence files out of Git. Commit the `.env.example` templates.

5. **Run Database Migrations**:
   ```bash
   alembic upgrade head
   ```

6. **Start the FastAPI Backend**:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   *The API will be available at `http://localhost:8000`. Interactive Swagger docs are at `http://localhost:8000/docs`.*

---

### Frontend Setup

For a custom backend URL, copy `frontend/.env.example` to `frontend/.env` and set `REACT_APP_API_URL`. This value is public in the browser bundle, so keep credentials in the backend environment.

1. **Navigate to the frontend directory**:
   ```bash
   cd frontend
   ```

2. **Install npm packages**:
   ```bash
   npm ci
   ```

3. **Start the React development server**:
   ```bash
   npm start
   ```
   *The dashboard will open automatically at `http://localhost:3000`.*

---

## 📡 API Reference

### Flag Evaluation API

### Authentication

Register through the web app using the registration key, then sign in. Each registered account can administer the shared workspace. Passwords are hashed with [Argon2id](https://argon2-cffi.readthedocs.io/en/stable/howto.html).

| Method | Endpoint | Access |
|---|---|---|
| `POST` | `/auth/register` | `X-Registration-Key` header and a JSON body with `name`, `email`, and `password` |
| `POST` | `/auth/login` | JSON body with `email` and `password`. Returns a bearer token valid for one hour. |
| `GET` | `/auth/me` | Bearer token. Returns the signed-in user's profile. |
| `POST` | `/auth/logout` | Bearer token. Revokes the current session before it expires. |
| `PUT` | `/auth/change-password` | Bearer token and a JSON body with `current_password` and `new_password`. Returns a replacement token and invalidates the previous tokens. |
| `GET`, `PUT` | `/notifications/preferences` | Bearer token. Reads or updates the signed-in user's `flag_changes` preference. |

Send the login token as `Authorization: Bearer <access_token>` on admin requests. Audit events and new flag versions identify the signed-in account by email. Use HTTPS when exposing the application outside localhost.

After upgrading from a version that predates server-side logout, sign in again to receive a token with a session ID.

Login and registration each allow five failed attempts per client IP in a fixed one-minute window. A blocked request returns `429` with a `Retry-After` header.

#### `POST /evaluate`
Evaluates whether a feature flag should be enabled for a given context.

Send the evaluation key as `X-API-Key: <evaluation_key>`.

**Request Body:**
```json
{
  "flag_key": "new_checkout_flow",
  "environment_name": "production",
  "user_context": {
    "user_id": 1042,
    "country": "US",
    "subscription": "premium",
    "groups": ["beta_testers"]
  }
}
```

**Response (`200 OK`):**
```json
{
  "success": true,
  "message": "Matched attribute rule (country = US)",
  "environment": "production",
  "flag": "new_checkout_flow",
  "type": "boolean",
  "enabled": true,
  "value": "true",
  "user_context": {"user_id": 1042, "country": "US", "subscription": "premium", "groups": ["beta_testers"]}
}
```

---

### Core REST Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/flags` | List all feature flags |
| `POST` | `/flags` | Create a new feature flag |
| `PUT` | `/flags/{id}` | Update flag state (records `FlagVersion` + `AuditLog`) |
| `DELETE` | `/flags/{id}` | Delete a flag and cascade associated rules |
| `GET` | `/flags/{id}/versions` | Retrieve version history and snapshots for a flag |
| `POST` | `/flags/{id}/rollback/{version}` | Restore the flag and its rules from a snapshot |
| `POST` | `/evaluate/test` | Test the same request body as `/evaluate` using a bearer token and leave analytics counts unchanged |
| `GET` | `/targeting-rules` | List all targeting rules |
| `POST` | `/targeting-rules` | Create a targeting rule (user ID, group, rollout %, attribute) |
| `PUT` | `/targeting-rules/{id}` | Update an existing targeting rule |
| `DELETE` | `/targeting-rules/{id}` | Delete a targeting rule |
| `GET` | `/environments` | List all environments (Development, Staging, Production) |
| `POST` | `/environments` | Create an environment |
| `PUT` | `/environments/{id}` | Update an environment |
| `DELETE` | `/environments/{id}` | Delete an environment and audit its removed flags |
| `GET` | `/audit-logs` | Retrieve recent audit logs |
| `GET` | `/evaluation-analytics` | Get real-time Redis-backed flag evaluation metrics |

### Review a release

Switch environments on **Feature flags** to see which flags are open to everyone, limited by rollout or targeting rules, or disabled. Open a flag by its key to review its rules and version history. Use **Who sees this?** to test a sample user without affecting analytics. Production changes ask for confirmation.

The public landing page includes an interactive demo with sample data. FeatureFlow follows your device's appearance by default. Choose System, Light, or Dark from the theme menu or **Settings → Appearance**.

---

## 🎯 Evaluation Engine & Targeting Rules

1. A disabled flag evaluates to off.
2. A matching user ID, group, or custom attribute rule turns the flag on. Group rules use `user_context.groups`.
3. If no targeting rule matches and a percentage rule exists, the evaluator places the user in a deterministic bucket from 0 to 99. The flag is on when the bucket is below the percentage. Requests without a user ID evaluate to off at this step.
4. If targeting rules exist and none applies, the flag is off. An enabled flag with no rules evaluates to on.

The API accepts only the `boolean` flag type. The `enabled` field reports the evaluation decision and `value` returns the configured `default_value` as a string or `null`. Percentage rollouts are targeting rules. The Boolean migration updates legacy types on flags and in version snapshots while preserving their rules and values.

Targeting operators include `=`, `==`, `equals`, `!=`, `not_equals`, `contains`, `starts_with`, `ends_with`, `in`, and `not_in`. A flag can have one percentage rule with an integer value from 0 to 100.

Flag keys are unique within an environment. Environment names are unique. Both must be nonblank and cannot contain colons.

Rollback uses the flag's version number and appends a new version and audit event. Earlier history is still readable, and rollback requires a stored snapshot. Per-environment analytics are collected from new evaluations.

Open a flag's details to see its versions and confirm a rollback. The migration converts non-numeric rollout values to zero and removes the old membership table only when it is empty.

---

## 🧪 Running Tests

The backend suite covers evaluation, caching, validation, snapshots, rollback, auditing, analytics, authentication, and user preferences. The API tests use SQLite and fakeredis.

```bash
python -m pytest
cd frontend
CI=true npm test -- --watchAll=false
npm run build
```

---

## Evaluation benchmark

With the backend running and a test flag configured, run:

```bash
python scripts/benchmark_evaluation.py --environment staging --flag new_checkout_flow --samples 200
```

The script reads `EVALUATION_API_KEY` from the shell or backend `.env`. It reports p50 and p95 end-to-end latency in milliseconds after 20 warm-up requests by default. It calls `/evaluate`, so benchmark traffic contributes to analytics.

## Known limits

FeatureFlow has no user roles. Every registered account can administer the shared workspace.

---

## 📄 License

This project is open-source and licensed under the [MIT License](LICENSE).

