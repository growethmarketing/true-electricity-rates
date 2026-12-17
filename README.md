# True Electricity Rates (prototype)

Texas electricity plan finder that ranks plans by what a home would actually pay, using the Power to Choose export.

- `public/` is the whole website (static). Cloudflare Pages serves this folder.
- `public/plans.json` is built from the Power to Choose CSV by `scripts/build_plans.py` (Oncor, English listings, no prepaid or time-of-use plans).
- `.github/workflows/refresh-plans.yml` re-downloads the export every 3 hours and commits `plans.json` only when plans changed. Each commit triggers a Cloudflare Pages deploy.

## Cloudflare Pages settings
- Framework preset: None
- Build command: (leave empty)
- Build output directory: `public`

## Manual refresh
GitHub > Actions > "Refresh plans from Power to Choose" > Run workflow.
