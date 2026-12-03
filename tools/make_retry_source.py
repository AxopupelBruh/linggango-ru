"""Собирает отдельный источник для повторного прогона отклонённых строк.

    python3 make_retry_source.py quests_new

Создаёт ``work/<src>_retry.json`` — словарь {EN: [...]} из строк, которые
валидатор отклонил (потерянные §-коды, разный счёт плейсхолдеров).
Дальше это обычный источник для раннера:

    python3 translate_via_mcode.py --source quests_new_retry --limit 0
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
WORK = HERE / "work"


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: make_retry_source.py <source>", file=sys.stderr)
        return 1
    source = sys.argv[1]
    done: dict[str, str] = {}
    failed: list = []
    for p in sorted(WORK.glob(f"mm_state_{source}_w*.json")):
        st = json.loads(p.read_text(encoding="utf-8"))
        done.update(st.get("done", {}))
        failed.extend(st.get("failed", []))

    retry: dict[str, list[str]] = {}
    for item in failed:
        en = item.get("text")
        if en and en not in retry:
            retry[en] = [item.get("error", "")]

    out = WORK / f"{source}_retry.json"
    out.write_text(json.dumps(retry, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"готово {len(done)}, отклонено {len(failed)}, уникальных к повтору {len(retry)}")
    print(f"  {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
