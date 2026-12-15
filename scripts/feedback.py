"""그림 피드백 만들기.

entries/<id>/entry.json 이 있고 feedback.json 이 없는 그림을 찾아
Claude에게 그림과 참고 사진을 보여 주고 보완 피드백을 받아 저장합니다.
ENTRY_ID 를 주면 그 그림만 다시 피드백을 받습니다.
마지막에 data/index.json 을 다시 만들고 커밋·푸시합니다.
"""

import base64
import datetime
import json
import os
import pathlib
import subprocess
import sys

import anthropic

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENTRIES = ROOT / "entries"
INDEX = ROOT / "data" / "index.json"
MODEL = os.environ.get("FEEDBACK_MODEL") or "claude-opus-5-5"
KST = datetime.timezone(datetime.timedelta(hours=9))

SYSTEM = """당신은 취미로 그림을 그리시는 60~70대 어머니를 돕는 다정하고 실력 있는 미술 선생님입니다.
어머니가 그린 그림과, 그림을 그릴 때 보고 그린 사진·풍경이 있으면 함께 받습니다.

원칙
- 존댓말로, 따뜻하고 구체적으로 씁니다. 칭찬은 진심으로, 보완점은 '이렇게 하면 더 좋아져요' 하고 방법까지 알려 드립니다.
- 그림에서 실제로 보이는 것만 말합니다. 어디를 말하는지 '왼쪽 위 하늘', '가운데 나무 그림자'처럼 위치를 짚어 드립니다.
- 보완점은 구도, 색, 명암, 원근, 형태, 선과 붓질 가운데 이 그림에서 가장 효과가 큰 2~3가지만 고릅니다.
- 참고 사진이 있으면 사진과 비교해 잘 살린 점과 놓친 점(빛의 방향, 색의 온도, 거리감 등)을 말해 줍니다. 사진을 똑같이 베끼라고 하지 말고, 그림만의 좋은 점은 살려 드립니다.
- 어려운 미술 용어는 피하고, 쓸 때는 짧게 풀어 줍니다.
- 재료(수채화, 아크릴, 색연필 등)가 적혀 있으면 그 재료에 맞는 방법을 알려 줍니다.
- 지난 그림에서 드렸던 보완점이 주어지면, 이번 그림에서 나아진 점이 보일 때만 짚어 드립니다.
- 한국어로만 씁니다. 각 문장은 짧게 씁니다.
"""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "good", "improve", "compare", "practice", "progress", "cheer"],
    "properties": {
        "summary": {"type": "string", "description": "그림 전체에 대한 한두 문장 총평"},
        "good": {"type": "array", "items": {"type": "string"}, "description": "잘된 점 2~3개"},
        "improve": {
            "type": "array",
            "description": "보완할 점 2~3개",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["area", "point", "how"],
                "properties": {
                    "area": {"type": "string", "description": "구도, 색, 명암, 원근, 형태, 선과 붓질 중 하나"},
                    "point": {"type": "string", "description": "무엇이 아쉬운지, 그림의 어느 부분인지"},
                    "how": {"type": "string", "description": "다음에 어떻게 하면 좋은지 구체적인 방법"},
                },
            },
        },
        "compare": {"type": "string", "description": "참고 사진과 비교한 내용. 참고 사진이 없으면 빈 문자열"},
        "practice": {"type": "string", "description": "다음 그림 전에 10~20분 해 볼 만한 연습 하나"},
        "progress": {"type": "string", "description": "지난 그림보다 나아진 점. 비교할 것이 없으면 빈 문자열"},
        "cheer": {"type": "string", "description": "따뜻한 응원 한마디"},
    },
}


def load_entries():
    entries = []
    for p in sorted(ENTRIES.glob("*/entry.json")):
        try:
            e = json.loads(p.read_text(encoding="utf-8"))
        except Exception as err:  # noqa: BLE001
            print(f"읽지 못한 기록: {p} ({err})")
            continue
        e["_dir"] = p.parent
        entries.append(e)
    return entries


def sort_key(e):
    return (e.get("date", ""), e.get("createdAt", ""))


def image_block(path):
    data = (ROOT / path).read_bytes()
    ext = pathlib.Path(path).suffix.lower()
    media = {".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}.get(ext, "image/jpeg")
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": media, "data": base64.standard_b64encode(data).decode()},
    }


def previous_notes(entry, entries):
    """이 그림보다 앞선 그림 2개에서 드린 보완점(글)."""
    earlier = [e for e in entries if sort_key(e) < sort_key(entry)]
    notes = []
    for e in sorted(earlier, key=sort_key)[-2:]:
        fb_path = e["_dir"] / "feedback.json"
        if not fb_path.exists():
            continue
        fb = json.loads(fb_path.read_text(encoding="utf-8"))
        items = "; ".join(f"{i.get('area')}: {i.get('point')}" for i in fb.get("improve", []))
        if items:
            notes.append(f"- {e.get('date')} {e.get('title') or '그림'}: {items}")
    return "\n".join(notes)


def ask_claude(client, entry, entries):
    content = [{"type": "text", "text": "[어머니가 그린 그림]"}, image_block(entry["painting"])]
    refs = entry.get("references") or []
    for i, ref in enumerate(refs, 1):
        content.append({"type": "text", "text": f"[보고 그린 사진·풍경 {i}]"})
        content.append(image_block(ref["path"]))

    info = [f"날짜: {entry.get('date')}"]
    if entry.get("title"):
        info.append(f"제목: {entry['title']}")
    if entry.get("materials"):
        info.append("재료: " + ", ".join(entry["materials"]))
    if entry.get("memo"):
        info.append(f"어머니 메모: {entry['memo']}")
    if not refs:
        info.append("참고 사진은 없습니다. compare 는 빈 문자열로 두세요.")
    prev = previous_notes(entry, entries)
    if prev:
        info.append("지난 그림에서 드렸던 보완점:\n" + prev)
    else:
        info.append("지난 그림 기록이 없습니다. progress 는 빈 문자열로 두세요.")
    content.append({"type": "text", "text": "\n".join(info) + "\n\n이 그림에 대한 피드백을 주세요."})

    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": content}],
    )
    if resp.stop_reason == "refusal":
        print(f"피드백을 받지 못했어요: {entry['id']}")
        return None
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
    try:
        fb = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        fb = json.loads(text[start : end + 1])
    fb["model"] = resp.model
    fb["createdAt"] = datetime.datetime.now(KST).isoformat(timespec="seconds")
    return fb


def build_index():
    out = []
    for e in sorted(load_entries(), key=sort_key, reverse=True):
        fb_path = e["_dir"] / "feedback.json"
        e.pop("_dir")
        e["feedback"] = json.loads(fb_path.read_text(encoding="utf-8")) if fb_path.exists() else None
        out.append(e)
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(
        json.dumps({"updatedAt": datetime.datetime.now(KST).isoformat(timespec="seconds"), "entries": out},
                   ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, check=check, text=True, capture_output=True)


def save_and_push(results):
    """다른 저장과 겹쳐도 되도록: 최신을 받아 피드백만 다시 쓰고 푸시."""
    for attempt in range(4):
        git("fetch", "origin", "main")
        git("reset", "--hard", "origin/main")
        for entry_id, fb in results.items():
            d = ENTRIES / entry_id
            if (d / "entry.json").exists():  # 그 사이 지워진 그림은 건너뜀
                (d / "feedback.json").write_text(json.dumps(fb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        build_index()
        git("add", "-A", "entries", "data")
        if git("diff", "--cached", "--quiet", check=False).returncode == 0:
            print("바뀐 것이 없어요.")
            return
        git("commit", "-m", f"그림 피드백 {len(results)}건")
        if git("push", "origin", "HEAD:main", check=False).returncode == 0:
            print("저장했어요.")
            return
        print(f"푸시가 겹쳐서 다시 시도해요 ({attempt + 1})")
    sys.exit("푸시하지 못했어요.")


def main():
    only = (os.environ.get("ENTRY_ID") or "").strip()
    entries = load_entries()
    todo = [e for e in entries if (e["id"] == only if only else not (e["_dir"] / "feedback.json").exists())]
    if not todo:
        print("피드백을 기다리는 그림이 없어요.")
        if os.environ.get("REBUILD_INDEX"):
            save_and_push({})
        return
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY 비밀값이 없어요. 저장소 Settings → Secrets and variables → Actions 에 넣어 주세요.")

    client = anthropic.Anthropic()
    results = {}
    for e in todo:
        print(f"피드백 만드는 중: {e['id']}")
        fb = ask_claude(client, e, entries)
        if fb:
            results[e["id"]] = fb
    save_and_push(results)


if __name__ == "__main__":
    main()
