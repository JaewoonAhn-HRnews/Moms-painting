"""새로 올라온 그림 사진을 구글 드라이브 "엄마그림" 폴더에 저장합니다.

GitHub 비밀값 GDRIVE_SCRIPT_URL(Apps Script 웹 앱 주소)과
GDRIVE_UPLOAD_KEY(Apps Script에 넣은 비밀번호)가 있어야 동작합니다.
같은 이름의 파일은 Apps Script 쪽에서 건너뛰므로 여러 번 돌려도 겹치지 않습니다.
"""

import base64
import json
import os
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent


def safe(text, limit=40):
    text = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", text or "").strip()
    return re.sub(r"\s+", " ", text)[:limit]


def new_entry_files():
    """이번 푸시에서 새로 생긴 entry.json 경로들. 알 수 없으면 전부."""
    if os.environ.get("UPLOAD_ALL") == "true":
        return sorted(ROOT.glob("entries/*/entry.json"))
    try:
        commits = json.loads(os.environ.get("PUSH_COMMITS") or "[]") or []
    except json.JSONDecodeError:
        commits = []
    added = {p for c in commits for p in c.get("added", []) if re.fullmatch(r"entries/[^/]+/entry\.json", p)}
    if not commits:
        return sorted(ROOT.glob("entries/*/entry.json"))
    return sorted(ROOT / p for p in added if (ROOT / p).exists())


def files_for(entry):
    date = entry.get("date", "")
    short = entry.get("id", "")[-4:]
    title = safe(entry.get("title"))
    base = "_".join(x for x in (date, title, short) if x)
    desc_parts = []
    if entry.get("materials"):
        desc_parts.append("재료: " + ", ".join(entry["materials"]))
    if entry.get("memo"):
        desc_parts.append("메모: " + entry["memo"])
    desc = "\n".join(desc_parts)
    out = [(entry["painting"], f"{base}_그림.jpg", desc)]
    for i, ref in enumerate(entry.get("references") or [], 1):
        out.append((ref["path"], f"{base}_참고{i}.jpg", f"{base}_그림.jpg 를 그릴 때 보고 그린 사진"))
    return out


def send(url, key, path, name, desc):
    data = base64.standard_b64encode((ROOT / path).read_bytes()).decode()
    body = json.dumps({"key": key, "files": [{"name": name, "mimeType": "image/jpeg", "data": data, "description": desc}]}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        text = r.read().decode("utf-8", "replace")
    try:
        res = json.loads(text)
    except json.JSONDecodeError:
        raise RuntimeError("Apps Script 응답을 읽지 못했어요. 웹 앱 배포 설정(액세스: 모든 사용자)을 확인해 주세요.")
    if not res.get("ok"):
        raise RuntimeError("비밀번호가 맞지 않아요 (GDRIVE_UPLOAD_KEY 확인)" if res.get("error") == "key" else str(res))
    return res["results"][0]


def main():
    url, key = os.environ.get("GDRIVE_SCRIPT_URL"), os.environ.get("GDRIVE_UPLOAD_KEY")
    if not url or not key:
        print("구글 드라이브 설정(GDRIVE_SCRIPT_URL, GDRIVE_UPLOAD_KEY)이 없어 건너뛰어요.")
        return
    entries = new_entry_files()
    if not entries:
        print("새로 올라온 그림이 없어요.")
        return
    failed = 0
    for p in entries:
        entry = json.loads(p.read_text(encoding="utf-8"))
        for path, name, desc in files_for(entry):
            if not (ROOT / path).exists():
                continue
            try:
                res = send(url, key, path, name, desc)
                print(("이미 있음: " if res.get("skipped") else "저장함: ") + name)
            except Exception as err:  # noqa: BLE001
                failed += 1
                print(f"실패: {name} ({err})")
    if failed:
        sys.exit(f"{failed}개 사진을 드라이브에 저장하지 못했어요.")


if __name__ == "__main__":
    main()
