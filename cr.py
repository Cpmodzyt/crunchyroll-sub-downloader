import os, json, sqlite3, uuid, time, html, re, subprocess, tempfile
import cloudscraper

sys_path = os.path.dirname(__file__)
import sys as _sys
_sys.path.insert(0, sys_path)
from config import (
    ETP_RT, CR_AUTH, CRDL_PATH, WORK_DIR, DB_PATH, EN_LANG,
    fresh_proxy as _cfg_fresh_proxy,
)

# All credentials/paths come from config.py (environment variables).
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
EN_SUBS_REPO = os.environ.get("EN_SUBS_REPO", "Cpmodzyt/Yozuki-English-Subs")
SI_SUBS_REPO = os.environ.get("SI_SUBS_REPO", "Cpmodzyt/Yozuki-Sinhala-Subs")

os.makedirs(WORK_DIR, exist_ok=True)


def fresh_proxy():
    return _cfg_fresh_proxy()


class CRClient:
    def __init__(self):
        self.token = None
        self.proxy = fresh_proxy()
        self.scraper = cloudscraper.create_scraper()

    def get_token(self):
        for attempt in range(3):
            try:
                device_id = str(uuid.uuid4())
                resp = self.scraper.post(
                    "https://www.crunchyroll.com/auth/v1/token",
                    data={"device_id": device_id, "device_type": "Firefox on Linux", "grant_type": "etp_rt_cookie"},
                    headers={"Authorization": CR_AUTH, "Content-Type": "application/x-www-form-urlencoded"},
                    cookies={"etp_rt": ETP_RT, "device_id": device_id},
                    proxies={"https": self.proxy, "http": self.proxy},
                    timeout=20,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    self.token = data.get("access_token")
                    country = data.get("country", "?")
                    print(f"Token OK (country={country})")
                    if country != "US":
                        print(f"  Non-US, rotating...")
                        self.proxy = fresh_proxy()
                        time.sleep(2)
                        continue
                    return True
                print(f"Token attempt {attempt+1} failed: {resp.status_code}")
                self.proxy = fresh_proxy()
                time.sleep(2)
            except Exception as e:
                print(f"Token attempt {attempt+1} error: {e}")
                self.proxy = fresh_proxy()
                time.sleep(2)
        return False

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def _request(self, method, url, **kwargs):
        kwargs.setdefault("proxies", {"https": self.proxy, "http": self.proxy})
        kwargs.setdefault("timeout", 20)
        for attempt in range(3):
            try:
                resp = self.scraper.request(method, url, headers=self._headers(), **kwargs)
                if resp.status_code == 401:
                    print("  401 token expired, refreshing...")
                    self.get_token()
                    resp = self.scraper.request(method, url, headers=self._headers(), **kwargs)
                elif resp.status_code == 403:
                    print("  403 Forbidden, cooldown 10 min...")
                    time.sleep(600)
                    self.proxy = fresh_proxy()
                    self.get_token()
                    resp = self.scraper.request(method, url, headers=self._headers(), **kwargs)
                elif resp.status_code == 429:
                    print("  429 rate limited, rotating proxy...")
                    self.proxy = fresh_proxy()
                    self.get_token()
                    time.sleep(5)
                    resp = self.scraper.request(method, url, headers=self._headers(), **kwargs)
                    if resp.status_code == 429:
                        print("  Still 429 after rotation, cooldown 10 min...")
                        time.sleep(600)
                        self.proxy = fresh_proxy()
                        self.get_token()
                        resp = self.scraper.request(method, url, headers=self._headers(), **kwargs)
                return resp
            except Exception as e:
                print(f"  Request error (attempt {attempt+1}/3): {e}")
                self.proxy = fresh_proxy()
                self.get_token()
                time.sleep(3)
        return None

    def get_browse(self, start=0, count=50, type_="series", sort="alpha"):
        url = f"https://www.crunchyroll.com/content/v2/discover/browse"
        params = {"start": start, "count": count, "type": type_, "sort": sort, "ratings": "true", "locale": "en-US"}
        resp = self._request("GET", url, params=params)
        if resp is None: return {}
        return resp.json() if resp.status_code == 200 else {}

    def get_seasons(self, series_id):
        url = f"https://www.crunchyroll.com/content/v2/cms/series/{series_id}/seasons"
        params = {"locale": "en-US"}
        resp = self._request("GET", url, params=params)
        if resp is None: return []
        data = resp.json() if resp.status_code == 200 else {}
        return data.get("data", [])

    def get_episodes(self, season_id):
        url = f"https://www.crunchyroll.com/content/v2/cms/seasons/{season_id}/episodes"
        params = {"locale": "en-US"}
        resp = self._request("GET", url, params=params)
        if resp is None: return []
        data = resp.json() if resp.status_code == 200 else {}
        return data.get("data", [])

    def _playback_request(self, url, proxy, token, timeout=30):
        """Run playback HTTP request in a subprocess with hard timeout to prevent hangs.
        Uses cloudscraper to solve Cloudflare challenges."""
        script = f'''
import json, cloudscraper
try:
    scraper = cloudscraper.create_scraper()
    r = scraper.get(
        {json.dumps(url)},
        headers={{"Authorization": "Bearer {token}"}},
        proxies={{"https": {json.dumps(proxy)}, "http": {json.dumps(proxy)}}},
        timeout={timeout}
    )
    print(json.dumps({{"status": r.status_code, "text": r.text}}))
except Exception as e:
    print(json.dumps({{"error": str(e)}}))
'''
        try:
            result = subprocess.run(
                ["python3", "-c", script],
                capture_output=True, text=True, timeout=timeout + 10
            )
            if result.returncode == 0 and result.stdout.strip():
                return json.loads(result.stdout.strip())
        except subprocess.TimeoutExpired:
            print("    Playback subprocess TIMEOUT")
        except Exception as e:
            print(f"    Playback subprocess error: {e}")
        return None

    def get_playback(self, episode_id):
        url = f"https://www.crunchyroll.com/playback/v3/{episode_id}/web/firefox/play"
        for attempt in range(5):
            try:
                result = self._playback_request(url, self.proxy, self.token)
                if result is None:
                    print(f"    Playback request timed out/failed, rotating proxy...")
                    self.rotate_proxy()
                    self.get_token()
                    time.sleep(5)
                    continue
                if "error" in result:
                    print(f"    Playback error: {result['error']}")
                    self.rotate_proxy()
                    time.sleep(5)
                    continue
                status = result.get("status")
                text = result.get("text", "")
                if status == 200:
                    try:
                        return json.loads(text)
                    except:
                        print("    Playback: invalid JSON response")
                        return {}
                elif status == 420:
                    wait = 15 + (attempt * 10)
                    print(f"    420 Too Many Streams, waiting {wait}s...")
                    time.sleep(wait)
                    self.rotate_proxy()
                    self.get_token()
                    continue
                elif status == 429:
                    print(f"    429 Too Many Requests, rotating proxy...")
                    self.rotate_proxy()
                    self.get_token()
                    time.sleep(5)
                    continue
                elif status in (403, 404):
                    return {}
                else:
                    print(f"    Playback status {status}")
                    return {}
            except Exception as e:
                print(f"    Playback error: {e}")
                self.rotate_proxy()
                time.sleep(5)
        return {}

    def rotate_proxy(self):
        self.proxy = fresh_proxy()
        print(f"  Rotated proxy")


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS anime (
        series_id TEXT PRIMARY KEY, title TEXT, total_episodes INTEGER, done INTEGER DEFAULT 0
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS episodes (
        episode_id TEXT PRIMARY KEY, series_id TEXT, season_num INTEGER, ep_num INTEGER,
        title TEXT, en_sub_url TEXT, en_sub_path TEXT, si_sub_path TEXT,
        pushed_en INTEGER DEFAULT 0, pushed_si INTEGER DEFAULT 0
    )""")
    conn.commit()
    return conn


def add_anime(conn, series_id, title, total):
    conn.execute("INSERT OR IGNORE INTO anime (series_id, title, total_episodes) VALUES (?,?,?)",
                 (series_id, title, total))
    conn.commit()


def add_episode(conn, ep_id, series_id, season, ep_num, title):
    conn.execute("INSERT OR IGNORE INTO episodes (episode_id, series_id, season_num, ep_num, title) VALUES (?,?,?,?,?)",
                 (ep_id, series_id, season, ep_num, title))
    conn.commit()


def get_pending_anime(conn):
    return conn.execute("SELECT series_id, title FROM anime WHERE done=0 ORDER BY title").fetchall()


def mark_anime_done(conn, series_id):
    conn.execute("UPDATE anime SET done=1 WHERE series_id=?", (series_id,))
    conn.commit()


def get_pending_episodes(conn, series_id):
    return conn.execute(
        "SELECT episode_id, season_num, ep_num, title FROM episodes WHERE series_id=? AND en_sub_url IS NULL ORDER BY season_num, ep_num",
        (series_id,)).fetchall()


def mark_sub_downloaded(conn, ep_id, sub_url, sub_path):
    conn.execute("UPDATE episodes SET en_sub_url=?, en_sub_path=? WHERE episode_id=?", (sub_url, sub_path, ep_id))
    conn.commit()


def mark_pushed(conn, ep_id, lang):
    col = "pushed_en" if lang == "en" else "pushed_si"
    conn.execute(f"UPDATE episodes SET {col}=1 WHERE episode_id=?", (ep_id,))
    conn.commit()


def clean_name(name):
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name
