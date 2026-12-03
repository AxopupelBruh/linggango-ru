"""Извлекает из новой сборки строки, которых ещё нет в текущем переводе.

Запуск:

    python3 extract_update_strings.py --instance /путь/к/новой/сборке/instance

Что делает:

1. Собирает ``en_us`` модов и KubeJS-пака (те же источники, что и
   ``build_resourcepack.py``).
2. Расшифровывает квесты FTB Quests (формат ``LGQ1:``) и вытаскивает из них
   видимый текст.
3. Сверяет всё с тем, что уже переведено, РОВНО теми источниками, которые
   реально использует сборка:

   * lang-файлы → ``mods_ru.json`` + ``stale_fix_ru.json`` + ``polish_fix_ru.json``
     (по тексту), ``key_overrides.json`` / ``mploc_ru.json`` (по namespace+ключ),
     собственный ``ru_ru`` мода и текущий собранный пак;
   * квесты → ``quests_ru.json`` (по тексту).

4. Раскладывает результат по файлам:

   ==================  =====================================================
   ``mods_new.json``   ``{EN: ["ns:key", ...]}`` — строки lang-файлов
   ``quests_new.json`` ``{EN: ["file:field", ...]}`` — строки квестов
   ``reuse.json``      ``{EN: {"ru": ..., "target": ..., "from": ...}}`` —
                       перевод уже есть в другом словаре, его достаточно
                       перенести в нужный
   ==================  =====================================================

Файлы кладутся в каталог ``--out`` (по умолчанию — ``work/`` рядом со
скриптом) и подходят как вход для ``run.py``:

    python3 run.py --source mods_new  --backend deepseek
    python3 run.py --source quests_new --backend deepseek
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lgq_crypt as C  # noqa: E402
import snbt_text  # noqa: E402
from lang_sources import _clean, dir_lang, lenient_json, mod_lang  # noqa: E402

HERE = Path(__file__).parent
REPO = HERE.parent
DATA = REPO / "data"

# Плоские словари {EN: RU}, из которых сборка пака берёт перевод lang-файлов.
LANG_FLAT = ("mods_ru.json", "stale_fix_ru.json", "polish_fix_ru.json")
# Словари по паре namespace + ключ.
LANG_NS = ("key_overrides.json", "mploc_ru.json")
# Словарь квестов — единственный, который читает apply_quests.py.
QUEST_FLAT = ("quests_ru.json",)
# Прочие словари: перевод оттуда можно перенести, но он не применяется сам.
OTHER_FLAT = ("ui_strings_ru.json", "patchouli_ru.json", "extra_ru.json",
              "runtime_missing_ru.json", "pack_script_ru.json")

# Поля FTB Quests, в которых лежит видимый игроку текст.
QUEST_FIELDS = ("title", "subtitle", "description", "hover")


def zwnj_free(text: str) -> str:
    return text.replace("‌", "").replace("‍", "")


def load_json(path: Path):
    if not path.exists():
        return None
    return lenient_json(path.read_text(encoding="utf-8"))


def collect_pack_lang(pack: Path) -> dict[str, dict[str, str]]:
    """ru_ru из нашего ресурспака (если он собран)."""
    out: dict[str, dict[str, str]] = defaultdict(dict)
    if not pack.exists():
        return out
    with zipfile.ZipFile(pack) as z:
        for name in z.namelist():
            if name.startswith("assets/") and name.endswith("/lang/ru_ru.json"):
                ns = name.split("/")[1]
                try:
                    data = _clean(lenient_json(z.read(name).decode("utf-8-sig", errors="replace")))
                except Exception:
                    data = {}
                if data:
                    out[ns].update(data)
    return out


def flat_dict(names) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in names:
        d = load_json(DATA / name)
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, str) and v.strip():
                    out.setdefault(k, v)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", default="", help="instance новой сборки")
    ap.add_argument("--old-instance", default="", help="instance старой сборки (для отделения новых строк от старых пробелов)")
    ap.add_argument("--old-quests", default="", help="каталог с ОРИГИНАЛЬНЫМИ (EN) квестами старой сборки")
    ap.add_argument("--out", default=str(HERE / "work"), help="куда складывать файлы")
    ap.add_argument("--pack", default=str(REPO / "install/resourcepacks/zz_linggango_ru.zip"))
    args = ap.parse_args()

    instance = Path(args.instance).expanduser().resolve()
    if not instance.exists():
        print(f"нет инстанса: {instance}", file=sys.stderr)
        return 1
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    # --- что уже переведено ----------------------------------------------
    lang_flat = flat_dict(LANG_FLAT)
    lang_flat_noz = {zwnj_free(k): v for k, v in lang_flat.items()}
    quest_flat = flat_dict(QUEST_FLAT)
    quest_flat_noz = {zwnj_free(k): v for k, v in quest_flat.items()}
    other_flat = flat_dict(OTHER_FLAT)
    other_flat_noz = {zwnj_free(k): v for k, v in other_flat.items()}

    ns_dicts: dict[str, dict[str, str]] = defaultdict(dict)
    for name in LANG_NS:
        d = load_json(DATA / name)
        if isinstance(d, dict):
            for ns, keys in d.items():
                if isinstance(keys, dict):
                    ns_dicts[ns].update(keys)

    pack = collect_pack_lang(Path(args.pack))

    # --- 1. en_us модов и KubeJS -------------------------------------------
    en_by_ns, ru_by_ns = mod_lang(instance / "mods")
    kubejs_en = dir_lang(instance / "kubejs")

    mods_new: dict[str, list[str]] = defaultdict(list)
    mods_gap: dict[str, list[str]] = defaultdict(list)
    reuse: dict[str, dict] = {}
    stats = defaultdict(int)

    # Старая сборка — чтобы отделить новые строки от давно не переведённых.
    old_en: dict[str, dict[str, str]] = {}
    if args.old_instance:
        old_mods = Path(args.old_instance).expanduser() / "mods"
        if old_mods.exists():
            old_en, _ = mod_lang(old_mods)

    def is_new(ns: str, key: str, val: str) -> bool:
        """True — строка новая или её текст изменился; False — старый пробел."""
        if not old_en:
            return True
        old = old_en.get(ns, {}).get(key)
        if old is None:
            return True
        return old != val

    for ns, keys in sorted(en_by_ns.items()):
        for key, val in keys.items():
            if not isinstance(val, str) or not val:
                continue
            stats["total"] += 1
            where = f"{ns}:{key}"
            # 1) точечная правка по ключу (применяется последним, всегда побеждает)
            if key in ns_dicts.get(ns, {}):
                stats["by_key"] += 1
                continue
            # 2) мод приложил свой русский перевод.
            #    Старый пак сюда НЕ входит: при пересборке он не источник,
            #    поэтому «перевод в старом паке» ничего не значит для новой сборки.
            mod_ru = ru_by_ns.get(ns, {}).get(key)
            if mod_ru and mod_ru.strip() and mod_ru != val:
                stats["by_mod"] += 1
                continue
            # 3) наш словарь по тексту (mods_ru + stale_fix + polish_fix)
            if val in lang_flat:
                stats["by_text"] += 1
                continue
            hit = lang_flat_noz.get(zwnj_free(val))
            if hit is not None:
                reuse[val] = {"ru": hit, "target": "mods", "from": "mods_ru (ZWNJ)"}
                stats["reuse"] += 1
                continue
            hit = other_flat.get(val)
            if hit is not None:
                reuse[val] = {"ru": hit, "target": "mods", "from": "other dict"}
                stats["reuse"] += 1
                continue
            if is_new(ns, key, val):
                mods_new[val].append(where)
                stats["need"] += 1
            else:
                mods_gap.setdefault(val, []).append(where)
                stats["gap"] += 1

    for ns, keys in sorted(kubejs_en.items()):
        for key, val in keys.items():
            if not isinstance(val, str) or not val:
                continue
            if key in ns_dicts.get(ns, {}):
                continue
            if val in lang_flat or val in other_flat:
                continue
            mods_new.setdefault(val, []).append(f"{ns}:{key}")
            stats["need"] += 1

    # --- 2. квесты ----------------------------------------------------------
    quests_dir = instance / "config/ftbquests/quests"
    quests_new: dict[str, list[str]] = defaultdict(list)
    quests_gap: dict[str, list[str]] = defaultdict(list)
    qstats = defaultdict(int)

    # Тексты ОРИГИНАЛЬНЫХ квестов старой сборки — по ним видно, что новое.
    old_quest_texts_noz: set[str] = set()
    if args.old_quests:
        oq = Path(args.old_quests).expanduser()
        if oq.exists():
            old_texts: set[str] = set()
            for f in sorted(oq.rglob("*.snbt")):
                raw = f.read_text(encoding="utf-8")
                if C.is_encrypted(raw):
                    try:
                        raw = C.decrypt(raw)
                    except Exception:
                        continue
                old_texts |= set(snbt_text.collect(raw))
            old_quest_texts_noz = {zwnj_free(t) for t in old_texts}
            print(f"оригинальных квестов старой сборки: {len(old_texts)} текстов")

    if quests_dir.exists():
        for f in sorted(quests_dir.rglob("*.snbt")):
            raw = f.read_text(encoding="utf-8")
            if C.is_encrypted(raw):
                try:
                    raw = C.decrypt(raw)
                except Exception as exc:
                    print(f"!! {f.name}: {exc}", file=sys.stderr)
                    continue
            qstats["files"] += 1
            rel = f.relative_to(quests_dir).as_posix()
            for field, text, _s, _e in snbt_text.iter_texts(raw):
                if field not in QUEST_FIELDS or not text:
                    continue
                qstats["total"] += 1
                if text in quest_flat:
                    qstats["exact"] += 1
                    continue
                hit = quest_flat_noz.get(zwnj_free(text))
                if hit is not None:
                    reuse.setdefault(text, {"ru": hit, "target": "quests", "from": "quests_ru (ZWNJ)"})
                    qstats["reuse"] += 1
                    continue
                hit = other_flat.get(text)
                if hit is not None:
                    reuse.setdefault(text, {"ru": hit, "target": "quests", "from": "other dict"})
                    qstats["reuse"] += 1
                    continue
                where = f"{rel}:{field}"
                if old_quest_texts_noz and zwnj_free(text) in old_quest_texts_noz:
                    # такой текст был в старой сборке, но перевода нет: старый пробел
                    quests_gap.setdefault(text, []).append(where)
                    qstats["gap"] += 1
                else:
                    quests_new.setdefault(text, []).append(where)
                    qstats["need"] += 1

    # --- 3. сохранение -----------------------------------------------------
    def dump(name, data):
        path = out_dir / name
        path.write_text(json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=1),
                        encoding="utf-8")
        print(f"  {path}  ({len(data)})")

    print(f"инстанс: {instance}")
    print(f"lang:  всего {stats['total']} | мод {stats['by_mod']} "
          f"| точечная {stats['by_key']} | по тексту {stats['by_text']} "
          f"| переиспользовать {stats['reuse']} | НОВЫЕ {stats['need']} | старых пробелов {stats['gap']}")
    print(f"квесты: файлов {qstats['files']} | строк {qstats['total']} "
          f"| есть перевод {qstats['exact']} | переиспользовать {qstats['reuse']} "
          f"| НОВЫЕ {qstats['need']} | старых пробелов {qstats['gap']}")
    dump("mods_new.json", mods_new)
    dump("quests_new.json", quests_new)
    dump("mods_gap.json", mods_gap)
    dump("quests_gap.json", quests_gap)
    dump("reuse.json", reuse)

    print(f"\nИТОГО к переводу через API: {len(mods_new) + len(quests_new)} "
          f"(lang {len(mods_new)} + квесты {len(quests_new)}); "
          f"переиспользовать без API: {len(reuse)}; "
          f"старых пробелов: {len(mods_gap) + len(quests_gap)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
