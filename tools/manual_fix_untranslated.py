"""Ручная правка строк, которые модель не перевела (бренды оставляем, слова — нет).

    python3 manual_fix_untranslated.py

Строки взяты из ``work/force_retranslate_done.json`` — там, где модель вернула
английский без изменений. Большинство из них — названия модов, форматы и
идентификаторы (их переводить нельзя). Но есть обычные слова и названия глав,
которые в старой сборке были переведены:

    Cognition → Познание,  MekaSuit → Мекакостюм,
    Mystical Agriculture → Мистическое земледелие,
    Flux Networks → Сети потока,  Foregoing → Отказ от промышленности.

Правка идёт по внутреннему тексту строки, поэтому разметка (<grad>, <shadow>)
не ломается.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
WORK = HERE / "work"
REPO = Path("/home/ax/Documents/Opencode/Для сборок переводов/github-archive/linggango-ru")

# (английский фрагмент внутри строки → русский). Фрагмент заменяется целиком,
# разметка вокруг него остаётся как есть.
REPLACEMENTS = [
    ("Cognition", "Познание"),
    ("Digital Miner", "Цифровой майнер"),
    ("Mekanism", "Меканизм"),
    ("MekaSuit", "Мекакостюм"),
    ("Mystical Agriculture", "Мистическое земледелие"),
    ("Every Spell", "Каждое заклинание"),
    ("Flux Networks", "Сети потока"),
    ("Foregoing", "Отказ от промышленности"),
    ("Ace's Spell Utils Configs", "Конфигурации утилит заклинаний Ace"),
    ("Ace's Spell Utils Example Items", "Примерные предметы утилит заклинаний Ace"),
    ("Ace's Spell Utils", "Утилиты заклинаний Ace"),
]

# Эти строки переводить нельзя: бренды, форматы, идентификаторы.
KEEP_AS_IS = (
    "ALS", "%s / %s mB %s", "%s BPM", "%s Mk II", "@hole_filler_mod",
    "AESir & Lucius.sketch", "Ace's Spell Utils", "Aenian", "Arcana %s / %s",
    "FOXINTU OS v7.0", "GUI x%s", "GameTechBC", "Grrh.. Mmggh.. Graah!",
    "IX", "Linggango Kinetic Integration", "Misa's Mods", "Peter Hont - Oves Evocans",
    "SpellLib/API", "VI", "VII", "X %s  Z %s", "[Shift]", "https://…", "v%s",
    "32 RPM, 256 SU", "4 RPM, 512 SU", "8 RPM, 256 SU", "128M FE, 720,000 FE/t",
    "16M FE, 120,000 FE/t", "2M FE, 20,000 FE/t", "QIO", "Create",
)


def apply_replacements(en: str) -> str | None:
    """Перевод для строки или None, если строку менять не нужно."""
    for src, dst in REPLACEMENTS:
        if src in en:
            # не трогаем, если английское слово уже часть другого имени
            return en.replace(src, dst)
    return None


def main() -> int:
    done = json.loads((WORK / "force_retranslate_done.json").read_text(encoding="utf-8"))
    pending = {k: v for k, v in done.items() if k == v}

    patch: dict[str, str] = {}
    for en in pending:
        ru = apply_replacements(en)
        if ru and ru != en:
            patch[en] = ru

    # переводы из повторного прогона, где модель всё-таки перевела
    for en, ru in done.items():
        if en != ru and en not in patch:
            patch[en] = ru

    for name in ("mods_ru.json", "quests_ru.json"):
        path = WORK / name
        data = json.loads(path.read_text(encoding="utf-8"))
        added = 0
        for en, ru in patch.items():
            if en in data and data[en] == en:
                data[en] = ru
                added += 1
            elif en not in data:
                data[en] = ru
                added += 1
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        (REPO / "data" / name).write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{name}: обновлено {added} записей, всего {len(data)}")

    print(f"\nручных правок: {len(patch)}")
    for en, ru in list(patch.items())[:20]:
        print(f"   {en[:70]!r}\n      → {ru[:70]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
