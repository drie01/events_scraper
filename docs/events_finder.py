#!/usr/bin/env python3
"""
Kathmandu Events & Hackathons Finder (search-API based)

Searches the open web (which indexes public LinkedIn posts, Instagram posts,
Luma, Meetup, Devpost, blogs, news) through a search API, then filters,
dates, dedupes and stores upcoming events.

Providers (set at least one key):
  BRAVE_API_KEY                     -> Brave Search API
  SERPER_API_KEY                    -> serper.dev (Google results)
  GOOGLE_API_KEY + GOOGLE_CSE_ID    -> Google Programmable Search

Usage:
  pip install requests
  python events_finder.py                 # run all queries, write events.md/html/json
  python events_finder.py --provider serper --days 120
  python events_finder.py --demo          # offline test with fake data
"""
import argparse
import difflib
import html
import json
import os
import re
import sqlite3
import sys
from datetime import date, datetime
from urllib.parse import urlparse, urlunparse

try:
    import requests
except ImportError:  # only needed for live searches
    requests = None

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
YEAR = date.today().year
YEARS = [YEAR, YEAR + 1]

TOPICS = [
    "hackathon", "tech event", "meetup", "workshop", "conference",
    "startup event", "ideathon", "datathon", "AI event", "summit",
]
PLACES = ["Kathmandu", "Nepal"]

# Sites worth targeting explicitly (public pages the search engines index)
SITE_QUERIES = [
    'site:lu.ma Kathmandu',
    'site:meetup.com Kathmandu tech',
    'site:devpost.com Nepal hackathon',
    'site:linkedin.com/posts hackathon Kathmandu',
    'site:linkedin.com/events Kathmandu',
    'site:instagram.com hackathon Kathmandu',
    'site:eventbrite.com Kathmandu',
    'site:mlh.io Nepal',
]

EVENT_WORDS = re.compile(
    r"hackathon|hack\s?fest|ideathon|datathon|buildathon|codeathon|meetup|workshop|"
    r"conference|summit|bootcamp|webinar|expo|fest|competition|challenge|"
    r"event|seminar|talk|demo day|pitch", re.I)
PLACE_WORDS = re.compile(r"kathmandu|lalitpur|patan|bhaktapur|nepal|kupondole|"
                         r"baneshwor|thamel|jhamsikhel|pulchowk|kirtipur", re.I)
ONLINE_WORDS = re.compile(r"online|virtual|remote|global", re.I)
NOISE_DOMAINS = ("pinterest.", "facebook.com/public", "tripadvisor.", "wikipedia.org")

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"

DATE_PATTERNS = [
    # 15 January 2027 / 15th Jan, 2027
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{MON}\.?,?\s+(20\d\d)\b", re.I), "dmy"),
    # January 15, 2027 / Jan 15th 2027
    (re.compile(rf"\b{MON}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)\b", re.I), "mdy"),
    # 2027-01-15
    (re.compile(r"\b(20\d\d)-(\d{2})-(\d{2})\b"), "iso"),
    # January 15 (no year) -> assume next occurrence
    (re.compile(rf"\b{MON}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*,?\s*\d{{4}})", re.I), "md"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{MON}\b(?!\.?,?\s+\d{{4}})", re.I), "dm"),
]


def _mon(s):
    return MONTHS[s[:3].lower()]


def extract_dates(text, today=None):
    """Return a sorted list of plausible event dates found in text."""
    today = today or date.today()
    found = set()
    for pat, kind in DATE_PATTERNS:
        for m in pat.finditer(text):
            g = m.groups()
            try:
                if kind == "dmy":
                    d = date(int(g[2]), _mon(g[1]), int(g[0]))
                elif kind == "mdy":
                    d = date(int(g[2]), _mon(g[0]), int(g[1]))
                elif kind == "iso":
                    d = date(int(g[0]), int(g[1]), int(g[2]))
                else:
                    mo, dy = (_mon(g[0]), int(g[1])) if kind == "md" else (_mon(g[1]), int(g[0]))
                    d = date(today.year, mo, dy)
                    if d < today:
                        d = date(today.year + 1, mo, dy)
                found.add(d)
            except ValueError:
                continue
    return sorted(found)


# --------------------------------------------------------------------------
# Search providers
# --------------------------------------------------------------------------
def _get(url, **kw):
    if requests is None:
        sys.exit("Install requests:  pip install requests")
    r = requests.get(url, timeout=20, **kw)
    r.raise_for_status()
    return r.json()


def search_brave(q, key, count=20):
    data = _get("https://api.search.brave.com/res/v1/web/search",
                headers={"X-Subscription-Token": key, "Accept": "application/json"},
                params={"q": q, "count": count, "freshness": "py"})
    return [{"title": r.get("title", ""), "url": r.get("url", ""),
             "snippet": r.get("description", ""), "age": r.get("age", "")}
            for r in data.get("web", {}).get("results", [])]


def search_serper(q, key, count=20):
    if requests is None:
        sys.exit("Install requests:  pip install requests")
    r = requests.post("https://google.serper.dev/search", timeout=20,
                      headers={"X-API-KEY": key, "Content-Type": "application/json"},
                      json={"q": q, "num": count, "gl": "np", "tbs": "qdr:y"})
    r.raise_for_status()
    return [{"title": x.get("title", ""), "url": x.get("link", ""),
             "snippet": x.get("snippet", ""), "age": x.get("date", "")}
            for x in r.json().get("organic", [])]


def search_google(q, key, cx, count=10):
    data = _get("https://www.googleapis.com/customsearch/v1",
                params={"key": key, "cx": cx, "q": q, "num": min(count, 10),
                        "gl": "np", "dateRestrict": "y1"})
    return [{"title": r.get("title", ""), "url": r.get("link", ""),
             "snippet": r.get("snippet", ""), "age": ""}
            for r in data.get("items", [])]


def get_search_fn(provider):
    provider = provider or (
        "brave" if os.getenv("BRAVE_API_KEY") else
        "serper" if os.getenv("SERPER_API_KEY") else
        "google" if os.getenv("GOOGLE_API_KEY") and os.getenv("GOOGLE_CSE_ID") else None)
    if provider == "brave" and os.getenv("BRAVE_API_KEY"):
        return lambda q: search_brave(q, os.environ["BRAVE_API_KEY"])
    if provider == "serper" and os.getenv("SERPER_API_KEY"):
        return lambda q: search_serper(q, os.environ["SERPER_API_KEY"])
    if provider == "google" and os.getenv("GOOGLE_API_KEY") and os.getenv("GOOGLE_CSE_ID"):
        return lambda q: search_google(q, os.environ["GOOGLE_API_KEY"], os.environ["GOOGLE_CSE_ID"])
    sys.exit("No search API key found. Set BRAVE_API_KEY, SERPER_API_KEY, "
             "or GOOGLE_API_KEY + GOOGLE_CSE_ID (or run with --demo).")


def build_queries():
    qs = list(SITE_QUERIES)
    for topic in TOPICS:
        for place in PLACES:
            qs.append(f'{topic} {place} {YEAR}')
    qs.append(f'hackathon Kathmandu {YEAR + 1}')
    qs.append('upcoming hackathon Nepal registration open')
    qs.append('"Kathmandu" "registration open" event')
    return qs


# --------------------------------------------------------------------------
# Processing
# --------------------------------------------------------------------------
def source_name(url):
    host = urlparse(url).netloc.lower().replace("www.", "")
    for key, label in [("linkedin", "LinkedIn"), ("instagram", "Instagram"),
                       ("lu.ma", "Luma"), ("meetup", "Meetup"), ("devpost", "Devpost"),
                       ("eventbrite", "Eventbrite"), ("mlh", "MLH"), ("facebook", "Facebook")]:
        if key in host:
            return label
    return host


def clean_url(url):
    p = urlparse(url)
    return urlunparse((p.scheme, p.netloc.lower().replace("www.", ""),
                       p.path.rstrip("/"), "", "", ""))


def to_event(r, today):
    text = f"{r['title']} {r['snippet']}"
    if any(n in r["url"] for n in NOISE_DOMAINS):
        return None
    if not EVENT_WORDS.search(text):
        return None
    in_np = bool(PLACE_WORDS.search(text))
    online = bool(ONLINE_WORDS.search(text))
    if not (in_np or online):
        return None
    dates = extract_dates(text, today)
    upcoming = [d for d in dates if d >= today]
    if dates and not upcoming:
        return None  # only past dates mentioned
    return {
        "title": re.sub(r"\s+", " ", r["title"]).strip(" -|"),
        "url": r["url"],
        "source": source_name(r["url"]),
        "snippet": re.sub(r"\s+", " ", r["snippet"]).strip(),
        "date": upcoming[0].isoformat() if upcoming else None,
        "location": "Kathmandu / Nepal" if in_np else "Online (open to Nepal)",
    }


def dedupe(events):
    out = []
    for e in events:
        dup = None
        for o in out:
            if clean_url(o["url"]) == clean_url(e["url"]):
                dup = o
                break
            same_day = o["date"] == e["date"]
            sim = difflib.SequenceMatcher(None, o["title"].lower(), e["title"].lower()).ratio()
            if sim > 0.85 or (same_day and e["date"] and sim > 0.65):
                dup = o
                break
        if dup:
            dup.setdefault("also_on", [])
            if e["url"] not in dup["also_on"]:
                dup["also_on"].append(e["url"])
            if not dup["date"] and e["date"]:
                dup["date"] = e["date"]
        else:
            out.append(e)
    return out


def save_db(events, path):
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE IF NOT EXISTS events(
        url TEXT PRIMARY KEY, title TEXT, source TEXT, date TEXT,
        location TEXT, snippet TEXT, first_seen TEXT)""")
    new = []
    for e in events:
        cur = con.execute("SELECT 1 FROM events WHERE url=?", (e["url"],))
        if not cur.fetchone():
            new.append(e)
            con.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",
                        (e["url"], e["title"], e["source"], e["date"], e["location"],
                         e["snippet"], date.today().isoformat()))
    con.commit()
    con.close()
    return new


def sort_key(e):
    return (e["date"] is None, e["date"] or "", e["title"])


def write_outputs(events, new_urls, outdir):
    os.makedirs(outdir, exist_ok=True)
    events = sorted(events, key=sort_key)
    with open(os.path.join(outdir, "events.json"), "w") as f:
        json.dump(events, f, indent=2, ensure_ascii=False)

    md = [f"# Events & hackathons in Kathmandu, Nepal\n",
          f"_Updated {datetime.now():%Y-%m-%d %H:%M}. {len(events)} listings "
          f"({len(new_urls)} new). Always confirm details on the source page._\n"]
    rows = []
    for e in events:
        badge = " 🆕" if e["url"] in new_urls else ""
        d = e["date"] or "date not found"
        md.append(f"- **{d}** · [{e['title']}]({e['url']}){badge}  \n"
                  f"  {e['source']} · {e['location']}")
        rows.append(
            f"<tr><td>{html.escape(d)}</td>"
            f"<td><a href='{html.escape(e['url'])}'>{html.escape(e['title'])}</a>{badge}"
            f"<div class='s'>{html.escape(e['snippet'][:180])}</div></td>"
            f"<td>{html.escape(e['source'])}</td><td>{html.escape(e['location'])}</td></tr>")
    with open(os.path.join(outdir, "events.md"), "w") as f:
        f.write("\n".join(md))
    page = f"""<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Kathmandu Events</title>
<style>body{{font:15px system-ui;max-width:900px;margin:2rem auto;padding:0 1rem}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:.5rem;border-bottom:1px solid #ddd;
vertical-align:top;text-align:left}}.s{{color:#666;font-size:13px;margin-top:2px}}
input{{padding:.5rem;width:100%;margin:1rem 0}}</style>
<h1>Events &amp; hackathons in Kathmandu</h1>
<input id=q placeholder="Filter (e.g. hackathon, AI, Luma)..." oninput="f()">
<table id=t><tr><th>Date<th>Event<th>Source<th>Where</tr>{''.join(rows)}</table>
<script>function f(){{const v=q.value.toLowerCase();
document.querySelectorAll('#t tr').forEach((r,i)=>{{if(i)r.style.display=
r.textContent.toLowerCase().includes(v)?'':'none'}})}}</script>"""
    with open(os.path.join(outdir, "events.html"), "w") as f:
        f.write(page)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
DEMO = [
    {"title": "Kathmandu AI Hackathon 2027 | Luma", "url": "https://lu.ma/ktm-ai-hack?utm=x",
     "snippet": "Join 200 builders at Patan Dhoka, Lalitpur. March 14, 2027. Registration open.", "age": ""},
    {"title": "Kathmandu AI Hackathon 2027 - Meetup", "url": "https://meetup.com/gdg-ktm/events/123",
     "snippet": "Hackathon in Kathmandu on 14 March 2027, hosted by GDG.", "age": ""},
    {"title": "Old Nepal Hackathon", "url": "https://example.com/old",
     "snippet": "Hackathon in Kathmandu, held on 5 May 2019.", "age": ""},
    {"title": "Cooking class Kathmandu", "url": "https://example.com/cook",
     "snippet": "Learn momo making in Thamel.", "age": ""},
    {"title": "Women in Tech Summit Nepal | LinkedIn", "url": "https://linkedin.com/posts/abc",
     "snippet": "Excited to announce our summit in Kathmandu this 22 Feb! Seats limited.", "age": ""},
    {"title": "Global online hackathon open to Nepal", "url": "https://devpost.com/x",
     "snippet": "Virtual hackathon, participants from Nepal welcome. Submissions close 2027-01-30.", "age": ""},
]


TYPE_HINTS = [("hackathon", "Hackathon"), ("ideathon", "Hackathon"), ("datathon", "Hackathon"),
              ("buildathon", "Hackathon"), ("codeathon", "Hackathon"), ("summit", "Conference"),
              ("conference", "Conference"), ("meetup", "Meetup"), ("workshop", "Meetup"),
              ("webinar", "Meetup"), ("fest", "Festival"), ("expo", "Festival"),
              ("competition", "Competition"), ("challenge", "Competition")]


def guess_type(text):
    t = text.lower()
    return next((v for k, v in TYPE_HINTS if k in t), "Meetup")


def write_site(events, site_dir, today):
    """Write site_dir/events.json for the static site, merged with the previous run.
    Undated events are left out (dates from snippets are only trusted when found)."""
    os.makedirs(site_dir, exist_ok=True)
    path = os.path.join(site_dir, "events.json")
    prev = []
    if os.path.exists(path):
        try:
            j = json.load(open(path))
            prev = j["events"] if isinstance(j, dict) else j
        except Exception:
            prev = []
    cur = [{"title": e["title"], "url": e["url"], "start": e["date"],
            "type": guess_type(e["title"] + " " + e["snippet"]),
            "where": e["location"], "note": e["snippet"][:160]} for e in events if e["date"]]
    merged = dedupe([dict(e, date=e["start"]) for e in cur + prev])  # fresh results win
    keep = [{k: v for k, v in e.items() if k not in ("date", "also_on")} for e in merged]
    keep = [e for e in keep if (e.get("end") or e["start"]) >= today.isoformat()]
    keep.sort(key=lambda e: (e["start"], e["title"]))
    with open(path, "w") as f:
        json.dump({"updated": today.isoformat(), "events": keep}, f, indent=1, ensure_ascii=False)
    print(f"Site data: {len(keep)} upcoming events -> {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["brave", "serper", "google"])
    ap.add_argument("--days", type=int, default=0, help="only keep events within N days (0 = all)")
    ap.add_argument("--out", default="output")
    ap.add_argument("--db", default="events.db")
    ap.add_argument("--site", help="also write events.json for a static site into this folder (e.g. docs)")
    ap.add_argument("--demo", action="store_true", help="run offline with sample data")
    args = ap.parse_args()

    today = date.today()
    raw = []
    if args.demo:
        raw = DEMO
    else:
        search = get_search_fn(args.provider)
        for q in build_queries():
            try:
                res = search(q)
                print(f"[{len(res):2d}] {q}")
                raw.extend(res)
            except Exception as ex:
                print(f"[err] {q}: {ex}", file=sys.stderr)

    events = [e for e in (to_event(r, today) for r in raw) if e]
    if args.days:
        cutoff = date.fromordinal(today.toordinal() + args.days).isoformat()
        events = [e for e in events if e["date"] is None or e["date"] <= cutoff]
    events = dedupe(events)
    if args.site:
        write_site(events, args.site, today)
    new = save_db(events, args.db)
    write_outputs(events, {e["url"] for e in new}, args.out)
    print(f"\n{len(raw)} raw results -> {len(events)} events ({len(new)} new). "
          f"See {args.out}/events.html")


if __name__ == "__main__":
    main()
