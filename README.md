# Kathmandu Events (auto-updating)

A static site (`docs/`) rebuilt every day by GitHub Actions from search-API results.
Your site: `https://<your-username>.github.io/<repo-name>/`

## Notes
- Each run merges new results into `docs/events.json` and drops events whose date has passed.
- Events without a date found in the snippet are skipped, so the list stays accurate.
- Dates come from search snippets, so keep the "confirm on the source page" note.
- Free search tiers cover this: about 30 queries a day.
- Run locally: `BRAVE_API_KEY=... python events_finder.py --site docs`
