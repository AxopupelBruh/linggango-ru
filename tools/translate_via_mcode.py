"""Перевод строк через MiniMax M3.1 Flash: `mm run 7 exec` с системным промтом.

    python3 translate_via_mcode.py --source mods_new --limit 1     # один чанк, замерить
    python3 translate_via_mcode.py --source quests_new            # все строки

Как работает:

1. Строки режутся на чанки (по суммарной длине и по числу).
2. Каждый чанк уходит в `mm run <аккаунт> exec` с системным промтом проекта
   (`docs/ПРОМТ_СИСТЕМНЫЙ_EN_RU.txt`) — модель MiniMax M3.1 Flash.
3. Ответ парсится и проверяется: число переводов, плейсхолдеры, §-коды,
   теги разметки. Недопустимое возвращается в очередь.
4. Состояние лежит в `work/mm_state_<source>.json` — процесс можно
   прерывать и продолжать.

Кредиты аккаунта списываются за каждый вызов, поэтому по умолчанию
идёт один чанк за раз с паузой; `--limit 0` — без ограничения.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
WORK = HERE / "work"
REPO = Path("/home/ax/Documents/Opencode/Для сборок переводов/github-archive/linggango-ru")
SYSTEM_PROMPT = REPO / "docs" / "ПРОМТ_СИСТЕМНЫЙ_EN_RU.txt"

MODEL = "minimax/MiniMax-M3.1-Flash"

# Плейсхолдеры, которые должны сохраниться один в один.
PH_RE = re.compile(r"%(?:\d+\$)?[sdf]|%\d+\.?\d*[sdf]|\{\d+\}|§[0-9a-fk-orA-FK-OR]")
# Открывающие/закрывающие теги разметки FTB Quests.
TAG_RE = re.compile(r"</?[a-zA-Z][a-zA-Z0-9_]*(?:\s[^<>]*)?>")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def extract_json(text: str):
    """Достаёт JSON-объект из ответа модели (может быть в ```-блоке)."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except Exception:  # noqa: BLE001
                    return None
    return None


def chunk_strings(items: list[str], max_chars: int, max_items: int) -> list[list[str]]:
    chunks = []
    cur: list[str] = []
    size = 0
    for s in items:
        add = len(s) + 3
        if cur and (size + add > max_chars or len(cur) >= max_items):
            chunks.append(cur)
            cur, size = [], 0
        cur.append(s)
        size += add
    if cur:
        chunks.append(cur)
    return chunks


def check_markup(src: str, ru: str) -> str:
    """Возвращает описание расхождения или пустую строку, если всё в порядке."""
    if not ru or not ru.strip():
        return "пустой перевод"
    sp = sorted(PH_RE.findall(src))
    rp = sorted(PH_RE.findall(ru))
    if sp != rp:
        return f"плейсхолдеры: было {sp} стало {rp}"
    st = sorted(TAG_RE.findall(src))
    rt = sorted(TAG_RE.findall(ru))
    if st != rt:
        return f"теги: было {len(st)} стало {len(rt)}"
    return ""


def run_chunk(account: str, chunk: list[str], timeout: int,
              session: str = "", note: str = "") -> tuple[list[str] | None, str, str]:
    payload = json.dumps(chunk, ensure_ascii=False, indent=0)
    prompt = (
        "Переведи на русский строки игрового интерфейса Minecraft-модпака, "
        "которые даны в JSON-массиве ниже.\n"
        f"В массиве {len(chunk)} строк.\n"
        "Верни ТОЛЬКО JSON-объект вида {\"translations\": [...]}, где в массиве "
        f"ровно {len(chunk)} элементов, в том же порядке, что и во входном массиве.\n"
        "Не добавляй пояснений, нумерации и комментариев. "
        "Переводи только видимый игроку текст.\n"
        "ЖЁСТКОЕ ПРАВИЛО РАЗМЕТКИ: все §-коды, плейсхолдеры %s/%d/%1$s, "
        "теги <grad ...>/<shadow ...> перепиши ДОСЛОВНО, в том же количестве "
        "и в том же порядке. Ни один §-код не добавляй и не убирай: "
        "в исходнике их ровно столько же, сколько должно быть в переводе.\n\n"
        f"ВХОД:\n{payload}"
    )
    if note:
        prompt += "\n" + note
    out_file = WORK / f"mm_raw_{os.getpid()}.json"
    cmd = [
        "mm", "run", account, "exec",
        "--model", MODEL,
        "--system-prompt-file", str(SYSTEM_PROMPT),
        "--permission", "full",
        "--output-format", "json",
        "--timeout", f"{timeout // 60}m",
        "-o", str(out_file),
        "--cwd", str(HERE),
    ]
    if session:
        cmd.extend(["--session", session])
    cmd.append(prompt)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 120)
    except subprocess.TimeoutExpired:
        return None, "таймаут", session
    raw = ""
    if out_file.exists():
        raw = out_file.read_text(encoding="utf-8")
        out_file.unlink(missing_ok=True)
    if not raw:
        raw = proc.stdout or ""
    # sessionId живёт в служебном JSON-обёртке exec --output-format json
    sid = session
    m = re.search(r'"sessionId"\s*:\s*"([^"]+)"', proc.stdout or "")
    if m:
        sid = m.group(1)
    if "translations" not in raw:
        err = proc.stdout[:300] if proc.stdout else "пустой ответ"
        return None, f"ошибка запуска: {err}", sid
    data = extract_json(raw)
    if not isinstance(data, dict):
        return None, f"не разобрался JSON: {raw[:200]}", sid
    items = data.get("translations")
    if not isinstance(items, list):
        return None, f"нет поля translations: {raw[:200]}", sid
    return [x if isinstance(x, str) else str(x) for x in items], "", sid


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="mods_new | quests_new")
    ap.add_argument("--account", default="7", help="аккаунт mm (по умолчанию 7)")
    ap.add_argument("--chunk-chars", type=int, default=9000)
    ap.add_argument("--chunk-items", type=int, default=45)
    ap.add_argument("--limit", type=int, default=1, help="сколько чанков за раз; 0 = все")
    ap.add_argument("--pause", type=float, default=2.0, help="пауза между чанками, с")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--session", default="", help="id сессии mcode для продолжения")
    ap.add_argument("--new-session-every", type=int, default=25,
                    help="начинать новую сессию каждые N чанков (иначе контекст растёт)")
    ap.add_argument("--shard", type=int, default=0, help="индекс шарда (с 0)")
    ap.add_argument("--shards", type=int, default=1, help="на сколько шардов резать")
    ap.add_argument("--state-file", default="", help="свой файл состояния (для параллельных воркеров)")
    ap.add_argument("--seed-file", default="", help="взять готовые переводы отсюда, не перезаписывая")
    ap.add_argument("--force-note", default="", help="дополнительное требование к переводу")
    ap.add_argument("--dry-run", action="store_true", help="только показать чанки")
    args = ap.parse_args()

    src_path = WORK / f"{args.source}.json"
    if not src_path.exists():
        print(f"нет {src_path}", file=sys.stderr)
        return 1
    data = load_json(src_path)
    items = sorted(data.keys())

    state_path = Path(args.state_file) if args.state_file else WORK / f"mm_state_{args.source}.json"
    state = load_json(state_path) if state_path.exists() else {"done": {}, "failed": []}
    if args.seed_file:
        seed = load_json(Path(args.seed_file))
        for k, v in seed.get("done", {}).items():
            state["done"].setdefault(k, v)
    if not args.session:
        args.session = state.get("session", "")
    done: dict[str, str] = state["done"]
    failed: list = state.get("failed", [])

    todo = [s for s in items if s not in done]
    all_chunks = chunk_strings(todo, args.chunk_chars, args.chunk_items)
    chunks = [c for i, c in enumerate(all_chunks) if i % args.shards == args.shard]
    print(f"источник: {args.source} | всего {len(items)} | готово {len(done)} | "
          f"в очереди {len(todo)} | чанков {len(all_chunks)} | "
          f"шард {args.shard}/{args.shards} → {len(chunks)} чанков | аккаунт {args.account}",
          flush=True)
    if args.dry_run:
        for i, ch in enumerate(chunks[:5]):
            print(f"  чанк {i}: {len(ch)} строк, {sum(len(s) for s in ch)} символов")
            print(f"    первая: {ch[0][:100]!r}")
        return 0

    budget = len(chunks) if args.limit == 0 else min(args.limit, len(chunks))
    print(f"обрабатываю {budget} чанков (лимит {args.limit})")
    session = args.session
    for i in range(budget):
        chunk = chunks[i]
        t0 = time.time()
        if args.new_session_every and i and i % args.new_session_every == 0:
            session = ""          # контекст и так распух — начинаем заново
        translations, err, session = run_chunk(args.account, chunk, args.timeout, session, args.force_note)
        dt = time.time() - t0
        if translations is None:
            print(f"[{i + 1}/{budget}] ❌ {err} ({dt:.0f} с)", flush=True)
            failed.append({"chunk": i, "error": err, "items": chunk[:5],
                           "lost": list(chunk)})
            continue
        if len(translations) != len(chunk):
            print(f"[{i + 1}/{budget}] ❌ число переводов не совпало: "
                  f"{len(translations)} вместо {len(chunk)} ({dt:.0f} с)")
            failed.append({"chunk": i, "error": "count mismatch",
                           "got": len(translations), "items": chunk[:5],
                           "lost": list(chunk)})
            continue
        bad = []
        for src, ru in zip(chunk, translations):
            problem = check_markup(src, ru)
            if problem:
                bad.append((src, ru, problem))
        good = {s: t for s, t in zip(chunk, translations)
                if not check_markup(s, t)}
        done.update(good)
        for src, ru, problem in bad:
            failed.append({"text": src, "got": ru, "error": problem})
        state["done"] = done
        state["failed"] = failed
        state["session"] = session
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[{i + 1}/{budget}] ✅ {len(good)}/{len(chunk)} принято, "
              f"{len(bad)} отклонено ({dt:.0f} с) | всего готово {len(done)}", flush=True)
        if i + 1 < budget:
            time.sleep(args.pause)

    print(f"\nготово переводов: {len(done)} | отклонено: {len(failed)} | "
          f"состояние: {state_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
