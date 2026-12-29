"""Daily refresh of data.json from YouTube and Instagram.

YouTube works with no key (public feed and pages). A free YT_API_KEY makes it more reliable.
Instagram needs IG_TOKEN, a read-only key for the account. Without it, Instagram stays as it is.
If any step fails, the last good numbers stay on the site.
"""
import io, json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
KEEP = 8


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def api(base, **q):
    return json.loads(get(base + "?" + urllib.parse.urlencode(q)))


def number(text):
    m = re.search(r"([\d.,]+)\s*([KMB]?)", text, re.I)
    return round(float(m[1].replace(",", "")) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m[2].upper()])


def clean(title):
    return re.sub(r"\s*#\w+", "", title).strip() or "Watch the video"


def save_image(urls, name):
    path = ROOT / "img" / name
    if path.exists():
        return f"img/{name}"
    from PIL import Image
    for url in urls:
        try:
            im = Image.open(io.BytesIO(get(url))).convert("RGB")
            im.thumbnail((480, 860))
            im.save(path, quality=85)
            return f"img/{name}"
        except Exception:
            continue
    raise RuntimeError(f"no cover image for {name}")


def feed(channel):
    root = ET.fromstring(get(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel}"))
    out = []
    for e in root.findall("a:entry", NS):
        url = e.find("a:link", NS).get("href")
        if "/shorts/" in url:
            out.append({"id": e.find("yt:videoId", NS).text, "title": clean(e.find("a:title", NS).text),
                        "views": int(e.find(".//m:statistics", NS).get("views")), "url": url})
    return out[:KEEP]


def youtube(d, key):
    y, errors = d["youtube"], []
    latest = feed(y["channel"])
    if not latest:
        raise RuntimeError("YouTube feed had no Shorts")
    old = {v["id"]: v for v in y["latest"]}
    for v in latest:
        v["title"] = old.get(v["id"], v)["title"]
        v["img"] = save_image([f"https://i.ytimg.com/vi/{v['id']}/{n}.jpg" for n in ("oardefault", "hqdefault")], f"yt_{v['id']}.jpg")
    y["latest"] = latest
    fixed = [v for v in d["hits"] + d["brands"] if v["on"] == "youtube"]
    if key:
        base = "https://www.googleapis.com/youtube/v3/"
        s = api(base + "channels", part="statistics", id=y["channel"], key=key)["items"][0]["statistics"]
        y.update(subscribers=int(s["subscriberCount"]), views=int(s["viewCount"]), videos=int(s["videoCount"]))
        got = api(base + "videos", part="statistics", id=",".join(v["id"] for v in fixed), key=key)["items"]
        views = {i["id"]: int(i["statistics"]["viewCount"]) for i in got}
        for v in fixed:
            v["views"] = views.get(v["id"], v["views"])
        return errors
    try:
        page = get("https://www.youtube.com/@Pandatalktech/about").decode("utf-8", "replace")
        new = {k: number(re.search(f'"{f}":"([^"]+)"', page)[1]) for k, f in
               (("subscribers", "subscriberCountText"), ("views", "viewCountText"), ("videos", "videoCountText"))}
        y.update(new)
    except Exception as e:
        errors.append(f"channel totals: {type(e).__name__}")
    for v in fixed:
        try:
            page = get(f"https://www.youtube.com/watch?v={v['id']}").decode("utf-8", "replace")
            v["views"] = int(re.search(r'"viewCount":"(\d+)"', page)[1])
        except Exception as e:
            errors.append(f"views for {v['id']}: {type(e).__name__}")
    return errors


def instagram(d, token):
    base, g = "https://graph.instagram.com/", d["instagram"]
    followers = int(api(base + "me", fields="followers_count", access_token=token)["followers_count"])
    try:
        items = api(base + "me/media", fields="id,media_type,permalink,thumbnail_url,caption", limit=30, access_token=token)["data"]
    except Exception:
        items = api(base + "me/media", fields="id,media_type,permalink,thumbnail_url", limit=30, access_token=token)["data"]
    old, latest = {v["id"]: v for v in g["latest"]}, []
    for i in items:
        if i["media_type"] != "VIDEO" or not i.get("thumbnail_url"):
            continue
        code = i["permalink"].rstrip("/").split("/")[-1]
        first = clean((i.get("caption") or "").split("\n")[0]) if i.get("caption") else "New on Instagram"
        title = old[code]["title"] if code in old else first[:70]
        latest.append({"id": code, "title": title, "views": None, "url": f"https://www.instagram.com/reel/{code}/",
                       "img": save_image([i["thumbnail_url"]], f"ig_{code}.jpg")})
        if len(latest) == KEEP:
            break
    g["followers"] = followers
    if latest:
        g["latest"] = latest


def main():
    path = ROOT / "data.json"
    d = json.loads(path.read_text("utf-8"))
    now, failed = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), False
    jobs = [("youtube", youtube, os.environ.get("YT_API_KEY", ""))]
    if os.environ.get("IG_TOKEN"):
        jobs.append(("instagram", instagram, os.environ["IG_TOKEN"]))
    else:
        print("instagram: no key, left as it is")
    for name, job, key in jobs:
        trial = json.loads(json.dumps(d))
        try:
            problems = job(trial, key) or []
            trial["updated"][name] = now
            d = trial
            print(f"{name}: updated", *problems, sep="\n  ")
        except Exception as e:  # never print the error text: it can hold the key
            failed = True
            print(f"{name}: failed ({type(e).__name__}), kept the last numbers")
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    used = {v["img"] for v in d["youtube"]["latest"] + d["instagram"]["latest"] + d["hits"] + d["brands"]}
    for f in [*ROOT.glob("img/yt_*"), *ROOT.glob("img/ig_*")]:
        if f"img/{f.name}" not in used:
            f.unlink()
    return failed


if __name__ == "__main__":
    sys.exit(main())
