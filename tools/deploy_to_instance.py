"""Деплой перевода в новый инстанс сборки Linggango.

    python3 deploy_to_instance.py

Кладёт:
  * ``resourcepacks/zz_linggango_ru.zip``   — наш пак переводов;
  * ``kubejs/client_scripts/ru_tooltip_translator.js`` — перевод подсказок;
  * ``mods/zz_linggango_ru_books.jar``      — перекрытие лут-таблиц книг;
  * ``datapacks/zz_linggango_ru_books/``     — тот же датапак;
  * ``options.txt`` — с ``lang:ru_ru`` и нашим паком в списке ресурспаков.

Список ресурспаков в ``options.txt`` чистится: в новой сборке часть паков
из старой отсутствует, и Minecraft ругается на недостающие файлы.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

WS = Path(__file__).resolve().parent
REPO = Path("/home/ax/Documents/Opencode/Для сборок переводов/github-archive/linggango-ru")
OLD = Path("/home/ax/.local/share/gdlauncher_carbon/data/instances/Linggango/instance")
NEW = Path("/home/ax/.local/share/gdlauncher_carbon/data/instances/Linggango1/instance")

PACK_NAME = "zz_linggango_ru.zip"
# Пак и тултип-скрипт собираются ПРЯМО в инстанс (build_resourcepack.py и
# build_tooltip_script.py). Копировать их отсюда нельзя — затрём свежую сборку
# старой из репозитория. Поэтому тут только проверка, а копия — как запасной
# вариант, если файла в инстансе нет.
PACK_SRC = REPO / "install/resourcepacks" / PACK_NAME
PACK_IN_INSTANCE = NEW / "resourcepacks" / PACK_NAME
SCRIPT_IN_INSTANCE = NEW / "kubejs/client_scripts/ru_tooltip_translator.js"
SCRIPT_SRC = REPO / "install/kubejs/client_scripts/ru_tooltip_translator.js"
BOOKS_JAR = REPO / "install/mods/zz_linggango_ru_books.jar"
BOOKS_PACK = REPO / "install/datapacks/zz_linggango_ru_books"
# Наш KubeJS-скрипт для книги «Measure of Stone»: страницы захардкожены в
# классе мода, lang-ключей нет — переписываем NBT. Класс в версии 2.0.0
# побайтово совпадает с 1.x, так что перевод остаётся валидным.
MEASURE_SCRIPT = REPO / "install/kubejs/server_scripts/ru_measure_of_stone.js"


def copy(src: Path, dst: Path) -> bool:
    if not src.exists():
        print(f"  НЕТ {src}")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    print(f"  {dst}  ({dst.stat().st_size // 1024} КБ)")
    return True


def fix_options() -> None:
    """options.txt: язык ru_ru, наш пак, и только те ресурспаки, что есть на диске.

    Список берём из старого инстанса (там автор включил свои паки), отбрасываем
    файлы, которых в новой сборке больше нет, и добавляем паки, приехавшие
    вместе с новой сборкой. Наш пак — последним: в 1.20.1 lang-файлы всех
    паков сливаются в одну карту, и побеждает пак, загруженный последним.

    Остальные настройки берём из файла инстанса, а не из старого: иначе мы бы
    затирали то, что игрок поменял уже в новой сборке.
    """
    src = OLD / "options.txt"
    dst = NEW / "options.txt"
    if not src.exists():
        print("  нет options.txt старой сборки — создаём минимальный")
        dst.write_text("lang:ru_ru\nresourcePacks:[\"file/" + PACK_NAME + "\"]\n",
                       encoding="utf-8")
        return

    # 1. Референсный список — из старого инстанса.
    old_text = src.read_text(encoding="utf-8")
    m = re.search(r"^resourcePacks:(\[.*\])$", old_text, re.M)
    packs: list[str] = []
    if m:
        try:
            packs = json.loads(m.group(1))
        except Exception:
            packs = re.findall(r'"([^"]+)"', m.group(1))

    rp_dir = NEW / "resourcepacks"
    kept: list[str] = []
    dropped: list[str] = []
    for p in packs:
        if p.startswith("file/"):
            fname = p[len("file/"):]
            if (rp_dir / fname).exists():
                kept.append(p)
            else:
                dropped.append(fname)
        else:
            kept.append(p)

    # 2. Паки, которые приехали с новой сборкой и в старом списке не было.
    known = {p[len("file/"):] for p in packs if p.startswith("file/")}
    added: list[str] = []
    for z in sorted(rp_dir.glob("*.zip")):
        if z.name not in known and z.name != PACK_NAME:
            kept.append(f"file/{z.name}")
            added.append(z.name)

    # 3. Наш пак — последним.
    our = f"file/{PACK_NAME}"
    if our in kept:
        kept.remove(our)
    kept.append(our)

    # 4. Пишем в файл инстанса, сохраняя его остальные настройки.
    base = dst.read_text(encoding="utf-8") if dst.exists() else old_text
    lines = []
    for line in base.splitlines():
        if line.startswith("resourcePacks:"):
            lines.append("resourcePacks:" + json.dumps(kept, ensure_ascii=False))
        elif line.startswith("lang:"):
            lines.append("lang:ru_ru")
        else:
            lines.append(line)
    if not any(l.startswith("lang:") for l in lines):
        lines.append("lang:ru_ru")
    if not any(l.startswith("resourcePacks:") for l in lines):
        lines.append("resourcePacks:" + json.dumps(kept, ensure_ascii=False))

    dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  {dst}: ресурспаков в списке {len(kept)} "
          f"(удалено отсутствующих: {len(dropped)}, добавлено из новой сборки: {len(added)})")
    if dropped:
        print(f"    нет на диске: {', '.join(dropped[:8])}{' …' if len(dropped) > 8 else ''}")
    if added:
        print(f"    добавлены: {', '.join(added)}")
    print(f"    наш пак последний: {kept[-1] == our}")



def main() -> int:
    if not NEW.exists():
        print(f"нет инстанса: {NEW}", file=sys.stderr)
        return 1
    print(f"деплой в {NEW}")
    print("ресурспак:")
    if PACK_IN_INSTANCE.exists():
        print(f"  {PACK_IN_INSTANCE}  ({PACK_IN_INSTANCE.stat().st_size // 1024} КБ) — собран на месте")
    else:
        copy(PACK_SRC, PACK_IN_INSTANCE)
    print("KubeJS-переводчик подсказок:")
    if SCRIPT_IN_INSTANCE.exists():
        print(f"  {SCRIPT_IN_INSTANCE}  ({SCRIPT_IN_INSTANCE.stat().st_size // 1024} КБ) — собран на месте")
    else:
        copy(SCRIPT_SRC, SCRIPT_IN_INSTANCE)
    print("jar с книгами:")
    copy(BOOKS_JAR, NEW / "mods/zz_linggango_ru_books.jar")
    print("KubeJS-перевод книги «Measure of Stone»:")
    copy(MEASURE_SCRIPT, NEW / "kubejs/server_scripts/ru_measure_of_stone.js")
    print("датапак с книгами:")
    dst = NEW / "datapacks/zz_linggango_ru_books"
    if BOOKS_PACK.exists():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(BOOKS_PACK, dst)
        print(f"  {dst}")
    else:
        print(f"  НЕТ {BOOKS_PACK}")
    print("options.txt:")
    fix_options()
    print("\nготово. Для видимости изменений нужен ПЕРЕЗАПУСК клиента.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
