# Service Pulse

A small Django operations dashboard for the supplied 30-day `service-usage.json` dataset. It includes a JSON API, service/date/search filters, request and error trends, service health summaries, an automatically surfaced error trend, and the underlying daily records.

## Run it

On Windows, run `run.bat` from this folder. It installs Django from `requirements.txt` and starts the local server at `http://127.0.0.1:8000/`.

Alternatively, install requirements with `python -m pip install -r requirements.txt`, then run `python manage.py runserver`.

## API

`GET /api/usage/` returns totals, service summaries, daily chart data, and filtered source rows. Optional query parameters are `service`, `start`, `end` (ISO `YYYY-MM-DD`), and `q` (matches service or region).

## Data choices

- Service names are trimmed and lowercased so casing variants such as `Payments-API` group together.
- Exact duplicate rows are counted once. If casing normalization reveals conflicting rows for the same service and date, the uniquely lowercased row is kept for metrics and the other row stays visible with an exclusion note. If there is no unique canonical row, all conflicting rows are excluded from metrics.
- The dashboard checks for missing service/day records and calls them out. The supplied data has no `web-gateway` row on 2026-10-19, alongside the conflicting payments label for that date; the data is not silently reassigned.
- Null p95 values stay visible as unavailable and are omitted from latency averages.
- Negative cost values are shown as a data note and treated as zero in spend totals.
- The automatic trend callout compares service error counts in the first and last seven distinct days. It appears only when the selected data contains at least 14 days.

Run the data handling checks with `python manage.py test dashboard`.

## Notes

This is a local development project; the Django settings use a development-only secret key and debug mode. Before deployment, configure production settings and serve static assets appropriately.
