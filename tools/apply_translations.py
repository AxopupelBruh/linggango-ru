"""Вливает переводы MiniMax M3.1 Flash в рабочие словари.

    python3 apply_translations.py

Что делает:

1. Берёт объединённые состояния ``work/mm_state_<src>_merged.json``
   (их собирает merge_states.py) и переносит переводы в:
   * ``work/mods_ru.json``   — строки lang-файлов;
   * ``work/quests_ru.json`` — строки квестов.
2. Добавляет переводы из ``work/reuse.json`` (те, что отличаются только ZWNJ).
3. Пишет те же файлы в зеркало репозитория ``<repo>/data/``.

Переводы никогда не перезаписывают уже существующие: в словаре остаётся
то, что уже было проверено руками.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).parent
WORK = HERE / "work"
REPO = Path("/home/ax/Documents/Opencode/Для сборок переводов/github-archive/linggango-ru")
DATA = REPO / "data"

TARGETS = {
    "mods_new": ("mods_ru.json", "mods_ru.json"),
    "quests_new": ("quests_ru.json", "quests_ru.json"),
}


def load(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="перезаписывать существующие переводы")
    args = ap.parse_args()

    reuse = load(WORK / "reuse.json", {})
    by_target: dict[str, dict[str, str]] = {"mods": {}, "quests": {}}
    for en, info in reuse.items():
        if isinstance(info, dict) and info.get("ru"):
            by_target.setdefault(info.get("target", "mods"), {})[en] = info["ru"]

    total_added = 0
    for source, (work_name, repo_name) in TARGETS.items():
        merged_path = WORK / f"mm_state_{source}_merged.json"
        merged = load(merged_path, {})
        fresh = merged.get("done", {})

        target = WORK / work_name
        dict_data = load(target, {})
        before = len(dict_data)
        added = 0
        for en, ru in fresh.items():
            if not ru or not ru.strip():
                continue
            if en in dict_data and not args.force:
                continue
            dict_data[en] = ru
            added += 1

        # переиспользуемые переводы — только если такой строки ещё нет
        reused = 0
        for en, ru in by_target.get("quests" if source == "quests_new" else "mods", {}).items():
            if en in dict_data:
                continue
            dict_data[en] = ru
            reused += 1

        save(target, dict_data)
        save(DATA / repo_name, dict_data)
        total_added += added
        print(f"{source}: переводов {before} → {len(dict_data)} "
              f"(новых {added}, переиспользовано {reused})")
        print(f"  {target}")
        print(f"  {DATA / repo_name}")
        failed = merged.get("failed", [])
        if failed:
            print(f"  не переведено: {len(failed)} (пойдут в повторный прогон)")

    print(f"\nвсего добавлено переводов: {total_added}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
