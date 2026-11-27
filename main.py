#!/usr/bin/env python3
"""Sub-only downloader — downloads English .srt subs from Crunchyroll,
uploads to Cloudflare R2."""
import os, sys, time, requests
sys.path.insert(0, os.path.dirname(__file__))

from cr import CRClient, init_db, add_anime, add_episode, get_pending_anime, mark_anime_done, get_pending_episodes, mark_sub_downloaded, mark_pushed, clean_name
from subs import download_subs_for_episode, upload_to_r2, WORK_DIR
from config import BETWEEN_EPISODES, BETWEEN_ANIME, fresh_proxy

TG_TOKEN = os.environ.get("TG_TOKEN", "")
TG_CHANNEL = os.environ.get("TG_CHAT_ID", "")


def tg_log(msg):
    try:
        requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHANNEL, "text": msg, "parse_mode": "HTML"},
            timeout=10)
    except Exception:
        pass


def scan_all(client, conn):
    tg_log("\U0001f50d <b>Scan started</b> \u2014 fetching all Crunchyroll titles")
    print("Scanning Crunchyroll...")
    for ctype in ("series", "movie"):
        start = 0
        while True:
            data = None
            for attempt in range(3):
                try:
                    data = client.get_browse(start=start, count=50, type_=ctype, sort="alpha")
                    break
                except Exception as e:
                    print(f"  Browse error (attempt {attempt+1}/3): {e}", flush=True)
                    client.proxy = fresh_proxy()
                    time.sleep(5)
            if data is None:
                print(f"  Failed after 3 retries at {ctype} start={start}, skipping rest", flush=True)
                break
            items = data.get("data", [])
            if not items:
                break
            for item in items:
                sid = item.get("id")
                title = item.get("title", "Unknown")
                if not sid:
                    continue
                total = (item.get("series_metadata") or {}).get("episode_count", 0) or 0
                if total == 0:
                    total = 1 if ctype == "movie" else 0
                add_anime(conn, sid, title, total)
                print(f"  + {title} ({total} ep)")
            start += len(items)
            time.sleep(0.3)
    tg_log("\u2705 <b>Scan complete</b>")
    print("Scan done.")


def process_anime(client, conn, series_id, title, idx, total_anime):
    print(f"\n[{series_id}] {title}")
    tg_log(f"\u25b6 <b>[{idx}/{total_anime}]</b> {title}")
    seasons = client.get_seasons(series_id)
    if not seasons:
        print("  No seasons, skipping")
        mark_anime_done(conn, series_id)
        return

    ep_count = 0
    pushed = 0
    skipped = 0

    for season in seasons:
        sid = season.get("id")
        if not sid:
            continue
        s_title = season.get("title", "")
        try:
            s_num = int("".join(c for c in s_title if c.isdigit()) or "1")
        except ValueError:
            s_num = 1

        episodes = client.get_episodes(sid)
        for ep in episodes:
            ep_id = ep.get("id")
            if not ep_id:
                continue
            meta = ep.get("episode_metadata") or {}
            ep_num = ep.get("episode_number", 0) or meta.get("episode_number", 0)
            ep_title = ep.get("title", "")
            add_episode(conn, ep_id, series_id, s_num, ep_num, ep_title)

    pending = get_pending_episodes(conn, series_id)
    total = len(pending)
    if total == 0:
        print("  All subs downloaded")
        mark_anime_done(conn, series_id)
        return

    tg_log(f"\U0001f4e5 <b>Downloading subs:</b> {title} ({total} eps)")
    print(f"  {total} episodes to download subs")
    for ep_id, s_num, ep_num, ep_title in pending:
        print(f"  S{s_num:02d}E{ep_num:02d} - Downloading sub...", flush=True)
        sub_url, srt_path = download_subs_for_episode(client, ep_id, title, s_num, ep_num)
        if not srt_path:
            print(f"    No sub available")
            skipped += 1
            continue

        mark_sub_downloaded(conn, ep_id, sub_url, srt_path)
        ep_count += 1

        en_path = srt_path
        en_dest = os.path.join(WORK_DIR, clean_name(title), f"Episode {ep_num:02d}.srt")
        if en_path != en_dest:
            os.makedirs(os.path.dirname(en_dest), exist_ok=True)
            if os.path.exists(en_path):
                os.rename(en_path, en_dest)
                en_path = en_dest

        r2_key = f"{clean_name(title)}/Episode {ep_num:02d}.srt"
        url = upload_to_r2(en_path, r2_key)
        if url:
            pushed += 1
            mark_pushed(conn, ep_id, "en")
            tg_log(f"\u2705 <b>EN:</b> {title} S{s_num:02d}E{ep_num:02d} ({pushed}/{total})")
            print(f"    \u2713 EN uploaded")
        else:
            print(f"    EN upload failed")

        time.sleep(BETWEEN_EPISODES)

    summary = f"\U0001f4ca <b>{title}</b>\nEN: {pushed}/{total} | Skipped: {skipped}"
    tg_log(summary)
    print(f"  {title}: {ep_count}/{total} subs, {pushed} uploaded, {skipped} skipped")
    mark_anime_done(conn, series_id)


def main():
    conn = init_db()
    cr = CRClient()
    while not cr.get_token():
        tg_log("\u274c Token failed, retrying in 30s...")
        print("Token failed, retrying in 30s...")
        time.sleep(30)

    anime_list = get_pending_anime(conn)
    if not anime_list:
        print("No anime in DB, scanning...")
        scan_all(cr, conn)
        anime_list = get_pending_anime(conn)

    total_anime = len(anime_list)
    tg_log(f"\U0001f680 <b>Bot started</b> \u2014 {total_anime} anime to process")
    print(f"\n{total_anime} anime to process")
    for i, (series_id, title) in enumerate(anime_list, 1):
        print(f"\n--- [{i}/{total_anime}] {title} ---")
        try:
            process_anime(cr, conn, series_id, title, i, total_anime)
        except Exception as e:
            tg_log(f"\u274c <b>Error:</b> {title} \u2014 {e}")
            print(f"  ERROR: {e}")
            import traceback; traceback.print_exc()
            cr.proxy = fresh_proxy()
            cr.get_token()
            mark_anime_done(conn, series_id)
        time.sleep(BETWEEN_ANIME)

    conn.close()
    tg_log(f"\U0001f389 <b>All done!</b> {total_anime} anime processed")
    print("\nAll done!")


if __name__ == "__main__":
    main()
