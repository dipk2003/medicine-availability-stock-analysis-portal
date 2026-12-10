# Render deployment

The Render deployment runs the Python FastAPI reference backend and the built React frontend in one Docker web service. It uses a separate managed PostgreSQL database. The existing Sites demo uses a different Worker/D1 adapter and is unaffected.

`render.yaml` defines both resources on explicitly selected free plans in Singapore. The database URL is supplied through Render's `fromDatabase` reference, never committed. The app normalizes Render's PostgreSQL URL to the installed psycopg 3 driver. Docker applies Alembic migrations before startup and listens on Render's `PORT`. Health endpoint: `/api/health`.

Live demo: https://medicine-availability-portal-demo.onrender.com

Docker build and PostgreSQL connectivity were verified on the deployed service.

## Deploy the Blueprint

1. Open https://dashboard.render.com/blueprint/new and select the GitHub repository `dipk2003/medicine-availability-stock-analysis-portal`.
2. Use the `main` branch and `render.yaml` at the repository root.
3. Confirm the two resources use the free plans, then create the Blueprint.
4. Wait for PostgreSQL, the Docker build and web-service health checks to complete.
5. Open the web service's actual `onrender.com` URL and check `/api/health`, `/docs` and the citizen, pharmacy and officer flows.

Only a confirmed successful deployment supplies the final Render URL; a guessed service hostname is not proof of deployment.

## Free-plan limits

According to [Render's free-plan documentation](https://render.com/docs/free), free web services sleep after inactivity and the first request can take time to wake them. Free PostgreSQL databases expire 30 days after creation and only one free PostgreSQL instance can be active per workspace. Upgrade decisions require an agreed hosting budget. No paid resources are selected by this Blueprint.

The prototype uses synthetic records and public demo credentials. Do not load real medical, patient or pharmacy records. The 30-day database limit should be planned for before sharing the demo as a long-term government evaluation environment. The existing independent demo URL remains available as a separate deployment.

Demo credentials: `pharmacy.demo` / `Pharmacy@123`; `officer.demo` / `Officer@123`.
