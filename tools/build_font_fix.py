"""Собирает пак с исправленным шрифтом: assets/minecraft/font/default.json.

Зачем. В сборке три мода кладут в `assets/minecraft/font/default.json` свои
провайдеры — только иконки, без букв:

    bbb-forge        1 провайдер (U+E000)
    brutality        6 провайдеров (эмодзи-иконки)
    simplyswords    11 провайдеров (U+AB39…)

Файл общий для всех: чей `default.json` выиграл, у того шрифт целиком.
В 1.20.1 файл берёт **первый** пак в списке ресурспаков, поэтому в итоге
текст в игре рисуется квадратами — букв нет вообще, ни латиницы, ни кириллицы.

Как устроено разрешение в 1.20.1 (проверено по коду клиента):

  * обычные файлы (шрифты, текстуры) — `getResource()`, побеждает **первый**
    пак в списке;
  * lang-файлы — `listResourceStacks()`, сливаются все, побеждает
    **последний** пак.

Поэтому перевод обязан лежать последним, а шрифт — в отдельном паке, который
ставится первым. Содержимое фикса берётся из merged-файла, который собирает
`build_resourcepack.py`: ванильный шрифт (ссылки на include/space,
include/default с битмапом nonlatin_european.png, где есть кириллица, и
include/unifont) плюс иконки модов, без ссылок на несуществующие текстуры.

Запуск:

    python3 build_resourcepack.py          # сначала пересобрать основной пак
    python3 build_font_fix.py               # затем этот
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INSTANCE = Path("/home/ax/.local/share/gdlauncher_carbon/data/instances/Linggango1/instance")

TRANSLATION_PACK = "zz_linggango_ru.zip"
FONT_PACK = "zz_linggango_font.zip"
DEFAULT_FONT = "assets/minecraft/font/default.json"
PACK_FORMAT = 15  # 1.20.1
DESCRIPTION = "Linggango RU — font fix (Cyrillic + mod icons)"


def merged_font() -> bytes:
    """Готовый default.json из основного пака (текст + иконки модов)."""
    for pack in (INSTANCE / "resourcepacks" / TRANSLATION_PACK,
                 REPO / "install/resourcepacks" / TRANSLATION_PACK):
        if pack.exists():
            with zipfile.ZipFile(pack) as z:
                if DEFAULT_FONT in z.namelist():
                    return z.read(DEFAULT_FONT)
    raise SystemExit(
        "нет merged-шрифта: сначала собери основной пак (build_resourcepack.py)")


def build(out_dir: Path) -> Path:
    font = merged_font()
    # на всякий случай проверяем, что в файле есть ссылки на текст
    providers = json.loads(font).get("providers", [])
    refs = {p.get("id") for p in providers if p.get("type") == "reference"}
    if "minecraft:include/default" not in refs:
        raise SystemExit(f"в merged-шрифте нет ссылки на include/default: {refs}")

    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / FONT_PACK
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("pack.mcmeta", json.dumps(
            {"pack": {"pack_format": PACK_FORMAT, "description": DESCRIPTION}},
            ensure_ascii=False, indent=2))
        z.writestr(DEFAULT_FONT, font)
    print(f"пак со шрифтом: {archive} ({archive.stat().st_size // 1024} КБ), "
          f"провайдеров: {len(providers)}")
    return archive


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "install/resourcepacks"))
    args = ap.parse_args()
    build(Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
