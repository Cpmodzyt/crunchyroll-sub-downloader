import os, sys, subprocess, time, re
import requests
import pysubs2
import boto3
from deep_translator import GoogleTranslator

sys.path.insert(0, os.path.dirname(__file__))
from config import R2_ACCOUNT_ID, R2_ACCESS_KEY, R2_SECRET_KEY, R2_BUCKET, R2_PUBLIC_URL, WORK_DIR

translator = GoogleTranslator(source="en", target="si")

# R2 client
r2 = boto3.client('s3',
    endpoint_url=f'https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com',
    aws_access_key_id=R2_ACCESS_KEY,
    aws_secret_access_key=R2_SECRET_KEY,
    region_name='auto',
)


def convert_ass_to_srt(ass_path):
    srt_path = ass_path.rsplit('.', 1)[0] + '.srt'
    try:
        subs = pysubs2.load(ass_path, encoding='utf-8')
        subs.save(srt_path, encoding='utf-8')
        return srt_path
    except Exception:
        pass
    try:
        subprocess.run(['ffmpeg', '-y', '-i', ass_path, srt_path],
                       capture_output=True, timeout=30)
        if os.path.exists(srt_path):
            return srt_path
    except Exception:
        pass
    return None


def translate_to_sinhala(en_srt_path):
    try:
        subs = pysubs2.load(en_srt_path, encoding='utf-8')
        lines_to_translate = [(i, line) for i, line in enumerate(subs) if line.text.strip()]
        if not lines_to_translate:
            return None

        for i, line in lines_to_translate:
            for attempt in range(3):
                try:
                    translated = translator.translate(line.text)
                    if translated:
                        line.text = translated
                    break
                except Exception:
                    time.sleep(0.5)

        si_srt_path = os.path.join(os.path.dirname(en_srt_path),
            os.path.basename(en_srt_path).replace('.srt', ' [si].srt'))
        subs.save(si_srt_path, encoding='utf-8')
        return si_srt_path
    except Exception as e:
        print(f'    Translate error: {e}')
        return None


def upload_to_r2(local_path, r2_key):
    try:
        r2.upload_file(local_path, R2_BUCKET, r2_key)
        url = f'{R2_PUBLIC_URL}/{r2_key}'
        print(f'    Uploaded: {url}')
        return url
    except Exception as e:
        print(f'    R2 upload error: {e}')
        return None


def download_subs_for_episode(cr, ep_id, anime_title, season_num, ep_num):
    playback = cr.get_playback(ep_id)
    if not playback:
        return None, None

    subs_data = playback.get('subtitles', {})
    if not subs_data and 'data' in playback:
        subs_data = playback['data'].get('subtitles', {})

    en_sub = subs_data.get('en-US') or subs_data.get('en') or subs_data.get('en-GB')
    if not en_sub:
        for locale, sub in subs_data.items():
            if locale.startswith('en'):
                en_sub = sub
                break
    if not en_sub:
        return None, None

    sub_url = en_sub.get('url')
    if not sub_url:
        return None, None

    folder = os.path.join(WORK_DIR, clean_name(anime_title))
    os.makedirs(folder, exist_ok=True)

    sub_path = os.path.join(folder, f'S{season_num:02d}E{ep_num:02d} [en].ass')
    try:
        resp = requests.get(sub_url, timeout=30)
        if resp.status_code == 200:
            with open(sub_path, 'wb') as f:
                f.write(resp.content)
            srt_path = convert_ass_to_srt(sub_path)
            if srt_path:
                os.remove(sub_path)
                return sub_url, srt_path
            return sub_url, sub_path
    except Exception as e:
        print(f'    Sub download error: {e}')

    return None, None


def clean_name(name):
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name
