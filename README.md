# Kathmandu Events (auto-updating)

A static site (`docs/`) rebuilt every day by GitHub Actions from search-API results.

## Setup (about 5 minutes)
1. Create a new GitHub repo and upload everything in this folder (keep the `.github` folder).
2. Repo **Settings > Secrets and variables > Actions > New repository secret**: add ONE of
   `BRAVE_API_KEY`, `SERPER_API_KEY`, or both `GOOGLE_API_KEY` and `GOOGLE_CSE_ID`.
3. **Settings > Pages**: Source = "Deploy from a branch", Branch = `main`, Folder = `/docs`.
4. **Actions** tab > "Update events" > **Run workflow** to do the first run now.
   After that it runs daily at 02:00 UTC (about 07:45 in Nepal).

Your site: `https://<your-username>.github.io/<repo-name>/`

## Notes
- Each run merges new results into `docs/events.json` and drops events whose date has passed.
- Events without a date found in the snippet are skipped, so the list stays accurate.
- Dates come from search snippets, so keep the "confirm on the source page" note.
- Free search tiers cover this: about 30 queries a day.
- Run locally: `BRAVE_API_KEY=... python events_finder.py --site docs`
