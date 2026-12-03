"""Сборка архива установки перевода для релиза на GitHub.

Структура архива — плоская, без обёртки: содержимое распаковывается
прямо в папку инстанса сборки.

    linggango-ru-v6.6.7.zip
    ├── README.md                              ← кратко о версии
    ├── УСТАНОВКА.md                           ← гайд
    ├── install.sh                             ← установка одной командой
    ├── resourcepacks/zz_linggango_ru.zip      ← перевод
    ├── resourcepacks/zz_linggango_font.zip    ← фикс шрифта
    ├── kubejs/…
    ├── mods/zz_linggango_ru_books.jar
    ├── datapacks/zz_linggango_ru_books/
    └── config/
        ├── collections_of_optimizations-common.toml  ← фикс краша на старте
        └── ftbquests/quests/…

Запуск:

    python3 build_release_archive.py                # → release/linggango-ru-v6.6.7.zip
    python3 build_release_archive.py --version 6.6.7 --build V6.6.7
"""
from __future__ import annotations

import argparse
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INSTALL = REPO / "install"
OUT_DIR = REPO / "release"

DEFAULT_VERSION = "6.6.7"
DEFAULT_BUILD = "V6.6.7"

#: README для архива — короткий, про версию. Полный остаётся в репозитории.
ARCHIVE_README = REPO / "docs" / "README_архива.md"

INSTALL_SH = """#!/usr/bin/env bash
# Установка русского перевода Linggango в папку инстанса сборки.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET="${1:-}"

if [ -z "$TARGET" ]; then
  echo "Укажи путь к папке сборки (та, где лежат mods, config, resourcepacks):"
  echo "  ./install.sh '/путь/к/папке/сборки'"
  exit 1
fi

if [ ! -d "$TARGET/mods" ]; then
  echo "ОШИБКА: в '$TARGET' нет папки mods. Это не папка сборки." >&2
  exit 1
fi

echo "Ставим перевод в: $TARGET"
STAMP="$(date +%Y%m%d_%H%M%S)"

# квесты: сохраняем текущие, если есть — пригодится, если сборка обновится
if [ -d "$TARGET/config/ftbquests/quests" ]; then
  cp -r "$TARGET/config/ftbquests/quests" \\
        "$TARGET/config/ftbquests/quests.backup.$STAMP"
  echo "  старые квесты сохранены: quests.backup.$STAMP"
fi

# конфиг collections_of_optimizations: тоже отдаём под бэкап, там настройки игрока
CFG="$TARGET/config/collections_of_optimizations-common.toml"
if [ -f "$CFG" ]; then
  cp "$CFG" "$CFG.backup.$STAMP"
  echo "  старый конфиг collections_of_optimizations сохранён"
fi

for d in resourcepacks kubejs mods datapacks config; do
  [ -d "$HERE/$d" ] || continue
  cp -r "$HERE/$d" "$TARGET/"
  echo "  скопировано: $d/"
done

echo
echo "Готово. Осталось проверить:"
echo "  1. в options.txt стоит  lang:ru_ru"
echo "  2. в списке ресурспаков наш zz_linggango_ru.zip ПОСЛЕДНИЙ"
echo "  3. в списке ресурспаков наш zz_linggango_font.zip ПЕРВЫЙ"
echo "  4. ПЕРЕЗАПУСТИТЬ игру — пак, скрипты и квесты читаются при старте"
"""


def build(version: str, build_name: str) -> Path:
    if not INSTALL.is_dir():
        raise SystemExit(f"нет папки {INSTALL}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stage = OUT_DIR / "_stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    # Содержимое install/ — прямо в корень архива, без обёртки.
    shutil.copytree(INSTALL, stage, dirs_exist_ok=True)

    (stage / "install.sh").write_text(INSTALL_SH, encoding="utf-8")
    (stage / "install.sh").chmod(0o755)

    # README архива: краткое описание версии. Полный README — в репозитории.
    if ARCHIVE_README.exists():
        shutil.copy2(ARCHIVE_README, stage / "README.md")
    else:
        print(f"нет {ARCHIVE_README} — README в архиве не будет", file=sys.stderr)

    # Гайд по установке.
    readme = REPO / "docs" / "УСТАНОВКА.md"
    if readme.exists():
        shutil.copy2(readme, stage / "УСТАНОВКА.md")
    else:
        (stage / "УСТАНОВКА.md").write_text(
            "# Установка\n\nСкопируй содержимое архива в корень папки сборки.\n",
            encoding="utf-8")

    archive = OUT_DIR / f"linggango-ru-v{version}.zip"
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(stage.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(stage))
    shutil.rmtree(stage, ignore_errors=True)
    return archive


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=DEFAULT_VERSION)
    ap.add_argument("--build", default=DEFAULT_BUILD)
    args = ap.parse_args()
    archive = build(args.version, args.build)
    print(f"архив: {archive} ({archive.stat().st_size // 1024} КБ)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
