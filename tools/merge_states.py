"""Собирает состояния параллельных воркеров в один итоговый словарь.

    python3 merge_states.py mods_new
    python3 merge_states.py quests_new --out work/quests_translated.json

Каждый воркер писал свой файл ``work/mm_state_<src>_w<акк>.json`` с общим
сидом, поэтому в них одни и те же уже готовые переводы — при объединении
берём объединение множеств, а не сумму.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).parent
WORK = HERE / "work"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    # ловим и повторные прогоны: mm_state_<src>_retry_w*.json, ..._missing_w*.json
    files = sorted(WORK.glob(f"mm_state_{args.source}*w*.json"))
    base = WORK / f"mm_state_{args.source}.json"
    if base.exists():
        files.append(base)

    done: dict[str, str] = {}
    failed: list = []
    for f in files:
        st = json.loads(f.read_text(encoding="utf-8"))
        for k, v in st.get("done", {}).items():
            done.setdefault(k, v)
        failed.extend(st.get("failed", []))

    src = WORK / f"{args.source}.json"
    total = len(json.loads(src.read_text(encoding="utf-8"))) if src.exists() else len(done)

    # одинаковые тексты могли прийти с разным переводом — такие помечаем
    conflicts: dict[str, set[str]] = {}
    for f in files:
        st = json.loads(f.read_text(encoding="utf-8"))
        for k, v in st.get("done", {}).items():
            if k in done and done[k] != v:
                conflicts.setdefault(k, {done[k]}).add(v)

    out = Path(args.out) if args.out else WORK / f"mm_state_{args.source}_merged.json"
    out.write_text(json.dumps({"done": done, "failed": failed}, ensure_ascii=False, indent=1),
                   encoding="utf-8")

    print(f"источник {args.source}: готово {len(done)} / {total} "
          f"({len(done) * 100 // max(total, 1)}%) | отклонено {len(failed)} | "
          f"конфликтов {len(conflicts)}")
    print(f"  записано: {out}")
    if failed:
        print("  отклонённые (пойдут в повторный прогон):")
        for item in failed[:10]:
            print(f"    - {json.dumps(item, ensure_ascii=False)[:150]}")
    if conflicts:
        print("  конфликтующие переводы (первые):")
        for k, vals in list(conflicts.items())[:5]:
            print(f"    - {k[:70]!r}: {len(vals)} вариантов")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
