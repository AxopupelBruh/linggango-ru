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
import subprocess
import sys
import time
from pathlib import Path

WS = Path(__file__).resolve().parent
REPO = Path("/home/ax/Documents/Opencode/Для сборок переводов/github-archive/linggango-ru")
OLD = Path("/home/ax/.local/share/gdlauncher_carbon/data/instances/Linggango/instance")
NEW = Path("/home/ax/.local/share/gdlauncher_carbon/data/instances/Linggango1/instance")

PACK_NAME = "zz_linggango_ru.zip"
# Пак с исправленным шрифтом: шрифт в 1.20.1 берёт первый пак в списке,
# lang-файлы — последний, поэтому это отдельный пак (см. build_font_fix.py).
FONT_PACK_NAME = "zz_linggango_font.zip"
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


def _parse_list(text: str) -> list[str]:
    m = re.search(r"^resourcePacks:(\[.*\])$", text, re.M)
    if not m:
        return []
    try:
        return json.loads(m.group(1))
    except Exception:
        return re.findall(r'"([^"]+)"', m.group(1))


def client_running() -> bool:
    """Запущен ли клиент? Он перезаписывает options.txt своим состоянием
    при выходе — и может затереть наш список ресурспаков."""
    try:
        out = subprocess.run(["pgrep", "-af", "java"], capture_output=True,
                             text=True, timeout=5).stdout
    except Exception:
        return False
    return any(("linggango" in line.lower() or "minecraft" in line.lower())
               for line in out.splitlines())


def backup_options(dst: Path) -> list[Path]:
    """Сохраняем снимок options.txt перед записью.

    Держим последние 5 снимков ``options.txt.bak-<время>`` — для отката руками.
    """
    made: list[Path] = []
    if not dst.exists():
        return made
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak = dst.with_name(f"options.txt.bak-{stamp}")
    shutil.copy2(dst, bak)
    made.append(bak)
    olds = sorted(dst.parent.glob("options.txt.bak-*"))
    for extra in olds[:-5]:
        extra.unlink()
    return made


def refresh_best(dst: Path) -> None:
    """``options.txt.linggango.bak`` — снимок, где список ресурспаков самый
    полный. Он же — источник правды, если текущий файл вдруг схлопнулся
    (такое уже случалось: 28 записей -> 2, файл переписывал запущенный клиент)."""
    best = dst.with_name("options.txt.linggango.bak")
    cur = len(_parse_list(dst.read_text(encoding="utf-8", errors="replace")))
    old_best = len(_parse_list(best.read_text(encoding="utf-8", errors="replace"))) \
        if best.exists() else 0
    if cur >= old_best:
        shutil.copy2(dst, best)


def fix_options() -> None:
    """options.txt: язык ru_ru, наш пак, и только те ресурспаки, что есть на диске.

    Список берём из самого инстанса, если игрок его уже настроил — его выбор
    не трогаем. Если списка нет (свежая сборка), берём его из старого инстанса
    (там автор включил свои паки), отбрасываем файлы, которых в новой сборке
    больше нет, и добавляем паки, приехавшие вместе с новой сборкой.

    Наш пак — последним: в 1.20.1 lang-файлы всех паков сливаются в одну
    карту, и побеждает пак, загруженный последним.

    Остальные настройки берём из файла инстанса, а не из старого: иначе мы бы
    затирали то, что игрок поменял уже в новой сборке.

    Страховка от потери записей: перед записью делаются бэкапы, а за основу
    берётся самый полный список, который мы вообще видели (текущий файл,
    старый инстанс или бэкап). Если после сборки списка записей стало меньше,
    чем было, — об этом печатается предупреждение.
    """
    src = OLD / "options.txt"
    dst = NEW / "options.txt"
    if not src.exists():
        print("  нет options.txt старой сборки — создаём минимальный")
        dst.write_text("lang:ru_ru\nresourcePacks:[\"file/" + PACK_NAME + "\"]\n",
                       encoding="utf-8")
        return

    old_text = src.read_text(encoding="utf-8", errors="replace")
    base_text = dst.read_text(encoding="utf-8", errors="replace") if dst.exists() else old_text

    # 0. Собираем все известные списки и берём самый полный.
    #    Списки игрока (текущий файл и его бэкапы) важнее списка старого
    #    инстанса: к старой сборке это вообще другой мир.
    player_lists: list[tuple[str, list[str]]] = [
        ("текущий options.txt", _parse_list(base_text)),
    ]
    best_bak = dst.with_name("options.txt.linggango.bak")
    if best_bak.exists():
        player_lists.append(
            ("бэкап options.txt.linggango.bak",
             _parse_list(best_bak.read_text(encoding="utf-8", errors="replace"))))
    for extra in sorted(dst.parent.glob("options.txt.bak-*")):
        player_lists.append(
            (extra.name,
             _parse_list(extra.read_text(encoding="utf-8", errors="replace"))))
    old_list = _parse_list(old_text)

    source, packs = max(player_lists, key=lambda c: len(c[1]))
    from_player = True
    if not packs:
        # Списка игрока нет вообще — берём авторский из старого инстанса.
        source, packs = "старый инстанс", old_list
        from_player = False
    cur_len = len(_parse_list(base_text))
    if cur_len != len(packs):
        print(f"  ВНИМАНИЕ: список ресурспаков в текущем options.txt короче, чем в "
              f"«{source}» ({cur_len} -> {len(packs)}). "
              f"Берём самый полный известный список.")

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

    # 2. Паки, которые приехали с новой сборкой. Если список свой (игрок его
    #    настроил сам) — не добавляем ничего лишнего.
    known = {p[len("file/"):] for p in packs if p.startswith("file/")}
    added: list[str] = []
    if not from_player:
        for z in sorted(rp_dir.glob("*.zip")):
            if z.name not in known and z.name != PACK_NAME:
                kept.append(f"file/{z.name}")
                added.append(z.name)

    # 3. Наш пак — последним.
    our = f"file/{PACK_NAME}"
    if our in kept:
        kept.remove(our)
    kept.append(our)

    # 3a. Пак с исправленным шрифтом — первым: в 1.20.1 файл шрифта берёт
    #     первый пак в списке, а lang-файлы — последний. Поэтому шрифт и
    #     перевод живут в разных паках и стоят по разные стороны списка.
    font_pack = f"file/{FONT_PACK_NAME}"
    if (rp_dir / FONT_PACK_NAME).exists():
        if font_pack in kept:
            kept.remove(font_pack)
        kept.insert(0, font_pack)

    # 4. Пишем в файл инстанса, сохраняя его остальные настройки.
    base = dst.read_text(encoding="utf-8", errors="replace") if dst.exists() else old_text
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

    # 4a. Бэкап ДО записи — чтобы список можно было вернуть руками.
    for bak in backup_options(dst):
        print(f"  бэкап: {bak.name}")

    dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    refresh_best(dst)
    print(f"  {dst}: ресурспаков в списке {len(kept)} "
          f"(удалено отсутствующих: {len(dropped)}, добавлено из новой сборки: {len(added)})")
    if dropped:
        print(f"    нет на диске: {', '.join(dropped[:8])}{' …' if len(dropped) > 8 else ''}")
    if added:
        print(f"    добавлены: {', '.join(added)}")
    print(f"    наш пак последний: {kept[-1] == our}")

    # 5. Предупреждение о потере записей: если что-то из списков игрока
    #    пропало — значит список потерял часть паков. Список старого инстанса
    #    здесь не считаем: там просто паки, которых в новой сборке нет.
    known_all = {p for _, lst in player_lists for p in lst}
    lost = sorted(known_all - set(kept))
    real_lost = [p for p in lost if p not in {f"file/{d}" for d in dropped}]
    if real_lost:
        print(f"  ВНИМАНИЕ: потеряно записей списка ресурспаков: {len(real_lost)}")
        for p in real_lost[:10]:
            print(f"    — {p}")
    if client_running():
        print("  ВНИМАНИЕ: клиент запущен — он перезапишет options.txt при выходе "
              "и может затереть список. Перезапусти игру перед деплоем или "
              "проверь список после выхода.")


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
    print("пак с исправленным шрифтом:")
    font_src = REPO / "install/resourcepacks" / FONT_PACK_NAME
    if font_src.exists():
        copy(font_src, NEW / "resourcepacks" / FONT_PACK_NAME)
    else:
        print(f"  НЕТ {font_src}")
    print("KubeJS-скрипты:")
    # Ставим все файлы из install/kubejs: кроме нашего переводчика подсказок
    # туда входят переведённые версии скриптов автора сборки
    # (ars-nouveau-ponders.js, tooltip_additions.js) — их нельзя оставлять
    # английскими.
    for src_js in sorted((REPO / "install/kubejs").rglob("*.js")):
        rel = src_js.relative_to(REPO / "install/kubejs")
        dst_js = NEW / "kubejs" / rel
        dst_js.parent.mkdir(parents=True, exist_ok=True)
        changed = "новый" if not dst_js.exists() else (
            "заменён" if dst_js.read_bytes() != src_js.read_bytes() else "актуален")
        copy(src_js, dst_js)
        print(f"  {changed}: kubejs/{rel}")
    print("jar с книгами:")
    copy(BOOKS_JAR, NEW / "mods/zz_linggango_ru_books.jar")
    print("датапак с книгами:")
    dst = NEW / "datapacks/zz_linggango_ru_books"
    if BOOKS_PACK.exists():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(BOOKS_PACK, dst)
        print(f"  {dst}")
    else:
        print(f"  НЕТ {BOOKS_PACK}")
    print("конфиг collections_of_optimizations (фикс краша на старте):")
    cfg_src = REPO / "install/config/collections_of_optimizations-common.toml"
    cfg_dst = NEW / "config/collections_of_optimizations-common.toml"
    if not cfg_dst.exists():
        # Файла нет (свежая сборка) — берём наш: дефолты + preSwapTicks = false
        copy(cfg_src, cfg_dst)
    else:
        # Файл есть — настройки игрока не трогаем, правим только одну строку.
        text = cfg_dst.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^\s*preSwapTicks\s*=\s*true\s*$", text, re.M):
            text = re.sub(r"^(\s*preSwapTicks\s*=\s*)true\s*$",
                          r"\1false", text, flags=re.M)
            cfg_dst.write_text(text, encoding="utf-8")
            print(f"  {cfg_dst.name}: preSwapTicks -> false")
        elif re.search(r"^\s*preSwapTicks\s*=", text, re.M):
            print(f"  {cfg_dst.name}: preSwapTicks уже false — не трогаем")
        else:
            print(f"  ВНИМАНИЕ: в {cfg_dst.name} нет ключа preSwapTicks — "
                  f"скопируй конфиг из архива вручную")
    print("options.txt:")
    fix_options()
    print("\nготово. Для видимости изменений нужен ПЕРЕЗАПУСК клиента.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
