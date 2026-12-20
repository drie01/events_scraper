# Kathmandu Events (auto-updating)
# Kathmandu Events & Hackathons

A small website that lists upcoming tech events, hackathons, summits and meetups in **Kathmandu, Nepal** (plus online events open to Nepal), and **updates itself every day**.

A scheduled GitHub Action runs a Python script that asks a **search API** for new events, filters and dates the results, merges them with the previous run, and publishes the list as a static site on GitHub Pages. There is no server to run and no scraping of LinkedIn or Instagram.

## Features

- Daily automatic refresh through GitHub Actions
- Works with **Brave Search**, **Serper** or **Google Programmable Search**
- Finds events across Luma, Meetup, Devpost, MLH, Eventbrite, news sites, and public LinkedIn and Instagram posts that search engines index
- Keeps only events in Kathmandu or Nepal, or online events open to Nepal
- Pulls dates from titles and snippets, and drops events that are already over
- Merges duplicates, such as the same hackathon listed on Luma and Meetup
- Static site with search and type filters (Hackathon, Conference, Meetup, Competition, Festival)
- Past events disappear from the page automatically

## How it works

```
search API  ->  filter  ->  extract dates  ->  dedupe  ->  merge with last run  ->  docs/events.json  ->  GitHub Pages
 (31 queries)   (place +     (upcoming        (URL +        (keep until the                              (docs/index.html
                 event       dates only)      fuzzy title)   event date passes)                           loads it)
                 words)
```

1. **Search.** The script runs about 30 queries: site-targeted ones such as `site:lu.ma Kathmandu` and `site:linkedin.com/posts hackathon Kathmandu`, plus topic and place combinations such as `hackathon Kathmandu 2027`.
2. **Filter.** A result is kept only if it mentions an event word (hackathon, meetup, summit and so on) and either a Nepal place name or "online/virtual".
3. **Dates.** Formats like `March 14, 2027`, `14 Mar 2027`, `2027-03-14` and `22 Feb` are recognized. A date with no year is read as its next occurrence. Results whose only dates are in the past are dropped.
4. **Dedupe.** Entries are merged by cleaned URL, then by fuzzy title match (and same date).
5. **Merge.** New results are combined with the previous `docs/events.json`, so an event stays listed until its date passes, even if a later search misses it.
6. **Publish.** The workflow commits `docs/events.json` if it changed, and GitHub Pages serves the update.


## Data and terms

This project deliberately does not scrape LinkedIn, Instagram or any other site. It only uses results returned by official search APIs, and links back to the original pages. Follow your search provider's terms of service, and respect the content owners' rights when you share the list.

