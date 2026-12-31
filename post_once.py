# بينشر بوست واحد من TMDB وبعدين يقفل. مصمم يشتغل على GitHub Actions.
import os, json, html
from datetime import datetime, timedelta, timezone
import asyncio
import httpx
from telegram import Bot

T = os.environ["BOT_TOKEN"]
K = os.environ["TMDB_KEY"]
CH = os.environ.get("CHANNEL", "@WorldofDrama2")

API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p/w500"
FRESH_DAYS = 30
MAX_PER_DAY = 6
STATE_FILE = "posted.json"
TZ = timezone(timedelta(hours=2))


def esc(s):
    return html.escape(str(s if s is not None else ""))


def load_state():
    try:
        return json.load(open(STATE_FILE, encoding="utf-8"))
    except Exception:
        return {"ids": [], "day": "", "count": 0}


def save_state(s):
    s["ids"] = s["ids"][-500:]
    json.dump(s, open(STATE_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def item_from(x):
    nm = x.get("name") or x.get("title")
    if not nm or not x.get("id"):
        return None
    return {"id": str(x["id"]), "title": nm,
            "desc": x.get("overview") or "ملخص غير متوفر",
            "rate": x.get("vote_average"),
            "img": (IMG + x["poster_path"]) if x.get("poster_path") else None}


async def fetch(client, path, params):
    try:
        r = await client.get(f"{API}{path}", params={"api_key": K, "language": "ar", **params})
        r.raise_for_status()
        return r.json().get("results", [])
    except Exception as e:
        print("TMDB ERR", path, e)
        return []


async def candidates():
    today = datetime.now(TZ).date()
    since = (today - timedelta(days=FRESH_DAYS)).isoformat()
    out, seen = [], set()
    async with httpx.AsyncClient(timeout=20) as client:
        for path, params in (
            ("/discover/tv", {"sort_by": "first_air_date.desc", "first_air_date.gte": since,
                              "vote_count.gte": "5"}),
            ("/discover/movie", {"sort_by": "primary_release_date.desc",
                                 "primary_release_date.gte": since,
                                 "primary_release_date.lte": today.isoformat(),
                                 "vote_count.gte": "5"}),
            ("/tv/on_the_air", {}),
            ("/trending/all/day", {}),
        ):
            for x in await fetch(client, path, params):
                it = item_from(x)
                if it and it["id"] not in seen:
                    seen.add(it["id"])
                    out.append(it)
    return out


def caption(it):
    rate = f"{it['rate']:.1f}" if it.get("rate") else "غير متوفر"
    return (f"<b>{esc(it['title'])}</b>\n\n{esc(it['desc'])}\n\n"
            f"⭐ التقييم: {rate}\n\n{CH}")


async def main():
    st = load_state()
    today = datetime.now(TZ).date().isoformat()
    if st.get("day") != today:
        st["day"], st["count"] = today, 0
    if st["count"] >= MAX_PER_DAY:
        print("وصلنا الحد الأقصى النهاردة")
        return

    posted = set(st["ids"])
    fresh = [c for c in await candidates() if c["id"] not in posted]
    if not fresh:
        print("مفيش جديد")
        return

    it = fresh[0]
    async with Bot(token=T) as bot:
        if it.get("img"):
            await bot.send_photo(CH, photo=it["img"], caption=caption(it), parse_mode="HTML")
        else:
            await bot.send_message(CH, text=caption(it), parse_mode="HTML")

    st["ids"].append(it["id"])
    st["count"] += 1
    save_state(st)
    print("اتنشر:", it["title"], "| عدد النهاردة:", st["count"])


asyncio.run(main())
