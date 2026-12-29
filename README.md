# PandaTalksTech website

- `index.html` is the page. `data.json` holds every number, title and link on it.
- `sync.py` refreshes `data.json` and the covers. `.github/workflows/daily.yml` runs it every day around 7:17 am India time and publishes the site.
- To go live: public repository, then Settings > Pages > Source: GitHub Actions.
- Optional secret `YT_API_KEY`: free YouTube Data API key. Without it the sync reads public YouTube pages, which can sometimes be blocked.
- Optional secret `IG_TOKEN`: read-only Instagram key (instagram_business_basic) for a professional account. It lasts 60 days. Without it Instagram numbers stay as last saved.
- "Most watched" and "Brand collabs" are picked by hand in `data.json`; their YouTube view counts update by themselves.
- If a daily run fails, the last good numbers stay up.
