# iFresh FastAPI Backend

## Local setup

```powershell
cd C:\GitHubRepos\vegratebackend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
sqlcmd -S localhost -E -Q "IF DB_ID(N'ifresh_dev') IS NULL CREATE DATABASE [ifresh_dev];"
alembic upgrade head
python -m scripts.seed_sample_catalog
uvicorn app.main:app --reload --port 8000
```

The sample catalog command looks for `src/data/generated-prices.json` under the
backend repository root. If the catalog is stored elsewhere, pass its path with
`python -m scripts.seed_sample_catalog --seed-file C:\path\to\generated-prices.json`.

The API documentation is at `http://localhost:8000/docs`. Use `.env` for local
secrets only. Never commit a real database URL or API key.
Create the first local administrator in a separate terminal with
`python -m scripts.create_admin`. It prompts for the account details, refuses to
replace an existing account, and is restricted to `APP_ENV=development`.

From the frontend repository root (`C:\GitHubRepos\vegrate`), copy `.env.example` to `.env.local` and set:

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
API_SERVER_BASE_URL=http://127.0.0.1:8000/api/v1
```

The public browser API URL is used by the cart, checkout and tracking pages.
The server-only URL is used by Next.js Server Components and must not use a
`NEXT_PUBLIC_` prefix. Neither value contains credentials.

The included `.env.example` database URL targets a local SQL Server instance
using Windows integrated authentication and ODBC Driver 18. Create the local
database first (for example `ifresh_dev`) and keep the database URL's database
name in sync. `Encrypt=no` is for local SQL Server only and must not be used in
production.

## SQL Server authentication

For local development, the recommended secure options are:

- Azure SQL Entra authentication with Microsoft ODBC Driver 18
- A local SQL Server with Windows or contained SQL authentication

Construct `DATABASE_URL` as an SQLAlchemy pyodbc URL, or use a URL containing
the ODBC connection string. The production backend should use Azure Managed
Identity when supported by the network, driver and database login setup.

## Security

- Passwords use Argon2id.
- Session identifiers are random and only SHA-256 hashes are stored.
- Cookies are HttpOnly and Secure in production.
- Production session cookies use `SameSite=None` for credentialed frontend/API
  requests. Prefer a custom API domain under `ifresh.food` instead of the
  cross-site Azure default hostname, which some browsers block as a third-party
  cookie.
- Google ID tokens are verified server-side against `GOOGLE_CLIENT_ID`. A
  verified Google email can link only to an existing verified customer account
  without privileged roles; otherwise the customer must sign in to the existing
  account first. New Google accounts receive only the regular `user` role.
- State-changing authentication and checkout requests require an allowed
  browser origin. CORS remains restricted to the configured frontend origin.
- Registration and login are rate limited per client IP in each API process.
  Configure a shared ingress/API-gateway rate limit for multi-worker or
  multi-instance production deployments.
- Public order and tracking endpoints require backend validation.
- Razorpay secrets are server-only and webhook signatures are verified.

Set `GOOGLE_CLIENT_ID` in the backend environment and
`NEXT_PUBLIC_GOOGLE_CLIENT_ID` in the frontend build environment to the same
Google OAuth Web application client ID. Production uses
`FRONTEND_URL=https://www.ifresh.food`; the frontend API base variables must
point to the actual FastAPI origin. Never expose backend secrets through
`NEXT_PUBLIC_` variables.
