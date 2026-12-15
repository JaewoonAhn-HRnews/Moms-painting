"""오늘의 추천 풍경 고르기.

위키미디어 공용(Wikimedia Commons)의 '추천 사진(Featured pictures)' 가운데
풍경 사진을 하루 한 장 골라 data/landscape/today.json 에 저장합니다.
- 가입이나 API 키가 필요 없습니다.
- 자유 이용 허락(CC BY, CC BY-SA, CC0, 퍼블릭 도메인) 사진만 고르고,
  화면에 사진 찍은 사람·이용 허락·원본 주소를 함께 보여 줍니다.
- ANTHROPIC_API_KEY 가 있으면 Claude가 사진을 보고 '그리기 메모'(왜 그리기 좋은지,
  구도, 색, 난이도, 그리는 순서)를 한국어로 써 줍니다. 그림으로 그리기 어려운 사진이면 다음 사진으로 넘어갑니다.
"""

import base64
import datetime
import hashlib
import html
import json
import os
import pathlib
import random
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "landscape"
TODAY = OUT_DIR / "today.json"
HISTORY = OUT_DIR / "history.json"
KST = datetime.timezone(datetime.timedelta(hours=9))
API = "https://commons.wikimedia.org/w/api.php"
UA = "PaintingHouseDaily/1.0 (personal hobby page; runs once a day on GitHub Actions)"
MODEL = os.environ.get("FEEDBACK_MODEL") or "claude-opus-5-5"

CATEGORIES = [
    "Category:Featured pictures of landscapes",
    "Category:Featured pictures of mountains",
    "Category:Featured pictures of lakes",
    "Category:Featured pictures of rivers",
    "Category:Featured pictures of coasts",
    "Category:Featured pictures of forests",
    "Category:Featured pictures of villages",
]
OK_LICENSE = re.compile(r"^(CC BY(-SA)?( \d(\.\d)?)?|CC0|Public domain|PD)", re.I)


def api(**params):
    time.sleep(1.5)  # 위키미디어가 너무 잦은 요청을 막아서 천천히
    params = {"format": "json", "formatversion": "2", **params}
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as err:
            body = err.read()[:300].decode("utf-8", "replace")
            print(f"위키미디어 요청 다시 시도 ({attempt + 1}): {err} {body}")
            time.sleep(int(err.headers.get("Retry-After") or 0) or 10 * (attempt + 1))
        except Exception as err:  # noqa: BLE001
            print(f"위키미디어 요청 다시 시도 ({attempt + 1}): {err}")
            time.sleep(5 * (attempt + 1))
    raise SystemExit("위키미디어 공용에 연결하지 못했어요.")


def members(category, kind):
    out, cont = [], {}
    while True:
        d = api(action="query", list="categorymembers", cmtitle=category, cmtype=kind, cmlimit="500", **cont)
        out += [m["title"] for m in d.get("query", {}).get("categorymembers", [])]
        if "continue" not in d or len(out) > 5000:
            return out
        cont = d["continue"]


def all_files():
    files, seen_cats = set(), set()
    for cat in CATEGORIES:
        for c in [cat] + members(cat, "subcat")[:12]:
            if c in seen_cats:
                continue
            seen_cats.add(c)
            files.update(t for t in members(c, "file") if t.lower().endswith((".jpg", ".jpeg")))
    print(f"후보 사진 {len(files)}장")
    return sorted(files)


def strip_html(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def info(titles):
    d = api(action="query", titles="|".join(titles), prop="imageinfo",
            iiprop="url|size|mime|extmetadata", iiurlwidth="1600",
            iiextmetadatafilter="LicenseShortName|LicenseUrl|Artist|ObjectName|ImageDescription")
    out = []
    for p in d.get("query", {}).get("pages", []):
        ii = (p.get("imageinfo") or [None])[0]
        if not ii:
            continue
        md = {k: strip_html(v.get("value")) for k, v in (ii.get("extmetadata") or {}).items()}
        out.append({
            "file": p["title"],
            "width": ii.get("width", 0), "height": ii.get("height", 0), "mime": ii.get("mime"),
            "image": (ii.get("thumburl") or ii.get("url") or "").split("?")[0],
            "original": (ii.get("url") or "").split("?")[0],
            "page": ii.get("descriptionurl"),
            "license": md.get("LicenseShortName", ""),
            "licenseUrl": md.get("LicenseUrl", ""),
            "artist": md.get("Artist", "")[:120],
            "name": md.get("ObjectName") or p["title"].removeprefix("File:").rsplit(".", 1)[0],
            "description": md.get("ImageDescription", "")[:600],
        })
    return out


def usable(c):
    if c["mime"] != "image/jpeg" or not c["image"] or not c["page"]:
        return False
    if c["width"] < 1600 or c["width"] < c["height"] * 1.15:  # 가로로 넉넉한 사진만
        return False
    if not OK_LICENSE.match(c["license"]) or "GFDL" in c["license"] and "CC" not in c["license"]:
        return False
    if c["license"].upper().startswith("CC BY") and not c["licenseUrl"]:
        return False
    return bool(c["artist"]) or c["license"].upper().startswith(("CC0", "PUBLIC", "PD"))


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


SYSTEM = """당신은 취미로 풍경화를 그리시는 60~70대 어머니께 매일 그릴 만한 풍경 사진을 골라 드리는 다정한 미술 선생님입니다.
사진 한 장을 보고, 이 사진을 보고 그리면 좋은 이유와 그리는 방법을 짧게 알려 드립니다.

원칙
- 존댓말로, 짧고 쉬운 문장으로 씁니다. 어려운 미술 용어는 피하고, 쓸 때는 짧게 풀어 줍니다.
- 사진에서 실제로 보이는 것만 말합니다. '왼쪽 아래 길', '가운데 산'처럼 위치를 짚어 드립니다.
- 사람 얼굴이 크게 나오거나, 글자·간판이 많거나, 너무 어둡거나, 지도처럼 위에서 내려다본 사진이거나, 풍경화로 그리기에 맞지 않으면 suitable 을 false 로 하고 나머지는 짧게 채웁니다.
- 재료는 수채화·아크릴·색연필 어느 것으로도 그릴 수 있게 알려 드리고, 재료별로 다른 점이 있으면 tip 에 씁니다.
- 한국어로만 씁니다.
"""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["suitable", "titleKo", "place", "why", "composition", "palette", "difficulty", "steps", "tip"],
    "properties": {
        "suitable": {"type": "boolean", "description": "풍경화로 그리기에 알맞은 사진인지"},
        "titleKo": {"type": "string", "description": "사진을 부르는 짧은 한국어 이름 (예: 알프스 호숫가의 아침)"},
        "place": {"type": "string", "description": "어느 나라 어디인지. 정보로 알 수 없으면 빈 문자열"},
        "why": {"type": "string", "description": "이 풍경이 그리기 좋은 이유 한두 문장"},
        "composition": {"type": "string", "description": "구도를 어떻게 잡으면 좋은지 한두 문장"},
        "palette": {
            "type": "array",
            "description": "이 그림에 필요한 주요 색 4~6개",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "hex"],
                "properties": {
                    "name": {"type": "string", "description": "쉬운 한국어 색 이름 (예: 맑은 하늘색)"},
                    "hex": {"type": "string", "description": "#RRGGBB"},
                },
            },
        },
        "difficulty": {"type": "string", "enum": ["쉬움", "보통", "어려움"]},
        "steps": {"type": "array", "items": {"type": "string"}, "description": "그리는 순서 3~4단계"},
        "tip": {"type": "string", "description": "재료나 시간에 관한 짧은 도움말 하나"},
    },
}


def ask_claude(client, cand, jpeg):
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                     "data": base64.standard_b64encode(jpeg).decode()}},
        {"type": "text", "text": f"사진 이름: {cand['name']}\n사진 설명(영어일 수 있음): {cand['description'] or '없음'}\n\n"
                                 "이 사진을 오늘 그릴 풍경으로 추천해 주세요."},
    ]
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=8000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": content}],
    )
    if resp.stop_reason == "refusal":
        return None
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return json.loads(text[text.find("{"): text.rfind("}") + 1])


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, check=check, text=True, capture_output=True)


def main():
    today = datetime.datetime.now(KST).date().isoformat()
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    force = os.environ.get("FORCE") == "true"
    if not force and TODAY.exists() and json.loads(TODAY.read_text(encoding="utf-8")).get("date") == today:
        print("오늘 추천은 이미 있어요.")
        return
    used = {h["file"] for h in history}

    files = [f for f in all_files() if f not in used]
    if not files:
        sys.exit("고를 수 있는 사진이 없어요.")
    seed = int(hashlib.sha256(today.encode()).hexdigest(), 16) + (int(time.time()) if force else 0)
    random.Random(seed).shuffle(files)

    client = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic
        client = anthropic.Anthropic()
    else:
        print("ANTHROPIC_API_KEY 가 없어서 그리기 메모 없이 사진만 골라요.")

    chosen, note, asked = None, None, 0
    for i in range(0, min(len(files), 200), 20):
        for cand in info(files[i:i + 20]):
            if not usable(cand):
                continue
            if client is None:
                chosen = cand
                break
            try:
                n = ask_claude(client, cand, download(cand["image"]))
            except Exception as err:  # noqa: BLE001
                print(f"그리기 메모를 받지 못했어요: {err}")
                chosen = cand
                break
            asked += 1
            if n and n.get("suitable"):
                chosen, note = cand, n
                break
            print(f"그리기에 맞지 않아 넘어가요: {cand['file']}")
            if asked >= 6:
                break
        if chosen or asked >= 6:
            break
    if not chosen:
        sys.exit("알맞은 사진을 찾지 못했어요.")

    if note:
        note.pop("suitable", None)
    rec = {
        "date": today,
        "file": chosen["file"],
        "name": chosen["name"],
        "image": chosen["image"],
        "original": chosen["original"],
        "page": chosen["page"],
        "artist": chosen["artist"],
        "license": chosen["license"],
        "licenseUrl": chosen["licenseUrl"],
        "source": "위키미디어 공용 (Wikimedia Commons)",
        "note": note,
        "createdAt": datetime.datetime.now(KST).isoformat(timespec="seconds"),
    }
    print(f"오늘의 풍경: {chosen['file']} ({chosen['license']}, {chosen['artist']})")

    for attempt in range(4):
        git("fetch", "origin", "main")
        git("reset", "--hard", "origin/main")
        hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
        hist = [h for h in hist if h.get("date") != today or h.get("file") == rec["file"]]
        if not any(h.get("file") == rec["file"] for h in hist):
            hist.insert(0, {k: rec[k] for k in ("date", "file", "page", "image")} | {
                "titleKo": (note or {}).get("titleKo", "")})
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        TODAY.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        HISTORY.write_text(json.dumps(hist[:400], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        git("add", "data/landscape")
        if git("diff", "--cached", "--quiet", check=False).returncode == 0:
            print("바뀐 것이 없어요.")
            return
        git("commit", "-m", f"오늘의 추천 풍경 {today}")
        if git("push", "origin", "HEAD:main", check=False).returncode == 0:
            print("저장했어요.")
            return
        print(f"푸시가 겹쳐서 다시 시도해요 ({attempt + 1})")
    sys.exit("푸시하지 못했어요.")


if __name__ == "__main__":
    main()
