"""Собирает пак с исправленным шрифтом: assets/minecraft/font/default.json.

Зачем. В сборке три мода кладут в `assets/minecraft/font/default.json` свои
провайдеры — только иконки, без букв:

    bbb-forge        1 провайдер (U+E000)
    brutality        6 провайдеров (эмодзи-иконки)
    simplyswords    11 провайдеров (U+AB39…)

Файл общий для всех: чей `default.json` выиграл, у того и шрифт целиком.
В 1.20.1 файл берёт **первый** пак в списке ресурспаков, поэтому в итоге
текст в игре рисуется квадратами — букв нет вообще, ни латиницы, ни кириллицы.

Как устроено разрешение в 1.20.1 (проверено по коду клиента):

  * обычные файлы (шрифты, текстуры) — `getResource()`, побеждает **первый**
    пак в списке;
  * lang-файлы — `listResourceStacks()`, сливаются все, побеждает
    **последний** пак.

Поэтому перевод обязан лежать последним, а шрифт — в отдельном паке, который
ставится первым. Содержимое фикса: ванильный default.json (ссылки на
include/space, include/default с кириллицей и include/unifont) плюс иконки
всех трёх модов, чтобы иконки в подсказках не пропали.

Запуск:

    python3 build_font_fix.py
    python3 build_font_fix.py --out /путь/к/папке
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INSTANCE = Path("/home/ax/.local/share/gdlauncher_carbon/data/instances/Linggango1/instance")

#: ванильный default.json 1.20.1 — из клиентского jar'а
VANILLA_CLIENT_JAR = Path(
    "/home/ax/.local/share/PrismLauncher/libraries/net/minecraft/client/"
    "1.20.1-20230612.114412/client-1.20.1-20230612.114412-extra.jar")

#: моды, которые подменяют шрифт своими иконками
ICON_MODS = (
    "bbb-forge-2.0pre4.jar",
    "brutality-0.8.5-1.20.1.jar",
    "simplyswords-forge-neoforge-1.70.2-1.20.1.jar",
)

PACK_NAME = "zz_linggango_font.zip"
PACK_FORMAT = 15  # 1.20.1
DESCRIPTION = "Linggango RU — font fix (Cyrillic + mod icons)"


def vanilla_providers() -> list[dict]:
    """Провайдеры ванильного шрифта: пробелы, битмап с кириллицей, unifont."""
    with zipfile.ZipFile(VANILLA_CLIENT_JAR) as z:
        data = json.loads(z.read("assets/minecraft/font/default.json"))
    return data["providers"]


def icon_providers() -> list[dict]:
    """Иконки из модов — чтобы после починки шрифта они не исчезли."""
    out: list[dict] = []
    for mod in ICON_MODS:
        path = INSTANCE / "mods" / mod
        if not path.exists():
            raise SystemExit(f"нет мода: {path}")
        with zipfile.ZipFile(path) as z:
            data = json.loads(z.read("assets/minecraft/font/default.json"))
        for p in data["providers"]:
            out.append({**p, "comment": f"{mod}: иконки"})
    return out


def build(out_dir: Path) -> Path:
    providers = icon_providers() + vanilla_providers()
    font = {"providers": providers}
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / PACK_NAME
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("pack.mcmeta", json.dumps(
            {"pack": {"pack_format": PACK_FORMAT, "description": DESCRIPTION}},
            ensure_ascii=False, indent=2))
        z.writestr("assets/minecraft/font/default.json", json.dumps(
            font, ensure_ascii=False, indent=2))
    return archive


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "install/resourcepacks"))
    args = ap.parse_args()
    archive = build(Path(args.out))
    print(f"пак со шрифтом: {archive} ({archive.stat().st_size // 1024} КБ)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
