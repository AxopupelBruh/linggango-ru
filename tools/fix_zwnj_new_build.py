"""Точечная чистка ZWNJ в переводах квестов.

    python3 fix_zwnj_new_build.py

В новой сборке автор убрал ZWNJ из английских квестов, значит и в русских
переводах маркеров быть не должно. Старые записи словаря (где ZWNJ ещё есть
в английском EN) не трогаем — они относятся к прежней сборке.

Чистит только те записи, где в EN маркеров нет, а в RU они остались
(перенос из старых переводов, в т.ч. из reuse.json).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
WORK = HERE / "work"
Z = "‌"

# Пробел перед ZWNJ или ZWNJ перед пробелом — плохое место для маркера.
BAD = re.compile(r"[ ]" + Z + "|" + Z + r"[ ]{2,}|" + Z + Z)


def main() -> int:
    path = WORK / "quests_ru.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for en, ru in list(data.items()):
        if not isinstance(ru, str) or Z not in ru:
            continue
        if Z in en:
            continue  # запись из прежней сборки — не трогаем
        new = ru.replace(Z, "")
        new = re.sub(r"[ ]{2,}", " ", new).strip()
        if new != ru:
            data[en] = new
            changed += 1
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    # проверка инвариантов по всему словарю
    bad = 0
    for en, ru in data.items():
        if not isinstance(ru, str) or Z not in ru:
            continue
        if BAD.search(ru) or ru.startswith(Z) or ru.endswith(Z):
            bad += 1
    print(f"очищено записей: {changed}")
    print(f"осталось записей с ZWNJ: {sum(1 for v in data.values() if isinstance(v, str) and Z in v)}")
    print(f"из них с нарушением инвариантов: {bad}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
