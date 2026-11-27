# crunchyroll-sub-downloader

Download **Crunchyroll subtitles** (English `en-US`, and Sinhala `si-LK` when
available) for a series, convert them to `.srt`, and optionally upload them to
Cloudflare R2. Built as a small Python CLI/daemon with optional Telegram
progress logging.

> Formerly named `Yozuki-Sub-Downloader`. No credentials are included in this
> repository — everything sensitive is read from environment variables.

## What it does

- Logs in to Crunchyroll with an `etp_rt` session cookie and refreshes its
  bearer token automatically.
- Lists seasons/episodes for a series ID and fetches subtitle tracks through
  Crunchyroll's playback API.
- Converts the timed text into clean `.srt` files and writes them to `WORK_DIR`.
- Handles `429`/rate limits with retries and conservative delays.
- Optionally uploads finished subtitles to an R2 bucket and posts progress to
  a Telegram chat.

## Install

```bash
git clone https://github.com/Cpmodzyt/crunchyroll-sub-downloader.git
cd crunchyroll-sub-downloader
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

`crdl` (the optional Crunchyroll downloader helper) is expected at `CRDL_PATH`;
set that variable to your own checkout if you use it.

## Configuration

Copy these into your shell or a **non-committed** `.env` file:

| Variable | Required | Purpose |
|---|---|---|
| `CR_ETP_RT` | yes | your Crunchyroll `etp_rt` cookie (log in in a browser, copy the cookie) |
| `TG_TOKEN` | no | Telegram bot token for progress logs |
| `TG_CHAT_ID` | no | chat that receives progress logs |
| `BRIGHTDATA_USER` / `BRIGHTDATA_PASS` | no | proxy credentials for datacenter IPs |
| `BRIGHTDATA_HOST` | no | proxy host (default `brd.superproxy.io:33335`) |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY` / `R2_SECRET_KEY` | no | Cloudflare R2 credentials |
| `R2_BUCKET` / `R2_PUBLIC_URL` | no | destination bucket and public URL |
| `WORK_DIR` / `DB_PATH` | no | local output directory and SQLite state file |
| `DOWNLOAD_DELAY` / `BETWEEN_EPISODES` / `BETWEEN_ANIME` | no | rate-limit delays in seconds |
| `GITHUB_TOKEN` | no | only for pushing releases |

Never commit real values. `.gitignore` excludes `.env`, `cookies.txt`, `tmp/`
and `*.db`.

## Usage

```bash
# 1. export your own Crunchyroll session (never commit it)
export CR_ETP_RT='<your etp_rt cookie>'

# 2. run the downloader (interactive series selection)
python main.py

# 3. only English subtitles, custom output dir
EN_LANG='en-US' SI_LANG='' WORK_DIR=./out python main.py
```

`cr.py` contains the API client (token refresh, playback requests, retry
logic), `subs.py` handles subtitle conversion and optional R2 upload, and
`config.py` is the single place that reads environment variables.

## Notes

- Use this only with accounts/content you are entitled to access. Respect
  Crunchyroll's terms of service and local law.
- If you expose a hosted version, put it behind authentication/TLS and keep all
  cookies and tokens in the host's secret store, never in git.
