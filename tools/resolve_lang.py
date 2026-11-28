#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Резолвер языков Minecraft 1.20.1 — считает ТОЧНО, что видит игрок.

Как это работает в игре (проверено по srg-классам 1.20.1:
net/minecraft/client/resources/language/ClientLanguage.class):
  1) список локалей = [en_us, <выбранная>]
  2) для каждого namespace (объединение по всем пакам)
  3) для каждого пака с assets/<ns>/lang/<loc>.json берётся getResourceStack() —
     это стек ВСЕХ паков по убыванию приоритета (снизу вверх)
  4) каждый файл парсится, его ключи кладутся в общую Map через put
     => ПО КЛЮЧУ побеждает пак с наивысшим приоритетом

Итог: это ПОКЛЮЧЕВОЕ слияние, а НЕ замена файла целиком.
Файл мода и файл пака объединяются; конфликт решается приоритетом пака.
Ресурспак НЕ обязан быть последним — он перекрывает лишь те ключи,
которые есть и в нём, и в более приоритетном паке.

Использование:
    python3 tools/resolve_lang.py [--instance ПУТЬ] [--log ФАЙЛ] [--out ФАЙЛ]
"""
import argparse, collections, json, os, re, zipfile

LOG_RE = re.compile(r"Reloading ResourceManager: (.*)$", re.M)
LANG_RE = re.compile(r"^assets/([^/]+)/lang/([^/]+)\.json$")


# ------------------------------------------------------------------ утилиты
def _mod_ids(jar_path):
    """modid'ы мода из META-INF/mods.toml."""
    ids = []
    try:
        with zipfile.ZipFile(jar_path) as zf:
            names = zf.namelist()
            for meta in ("META-INF/mods.toml", "META-INF/neoforge.mods.toml"):
                if meta not in names:
                    continue
                data = zf.read(meta).decode("utf-8", "replace")
                ids += re.findall(r'^\s*modId\s*=\s*"([^"]+)"', data, re.M)
    except Exception:
        pass
    return ids


def _find_vanilla_jar(instance):
    cands = []
    ij = os.path.join(instance, "minecraftinstance.json")
    if os.path.exists(ij):
        try:
            d = json.load(open(ij, encoding="utf-8"))
            ver = (d.get("minecraft") or {}).get("version")
            if ver:
                cands.append(os.path.expanduser(
                    f"~/.local/share/gdlauncher_carbon/data/versions/{ver}/{ver}.jar"))
        except Exception:
            pass
    cands += [
        os.path.expanduser("~/Documents/curseforge/minecraft/Install/versions/1.20.1/1.20.1.jar"),
        os.path.expanduser("~/.minecraft/versions/1.20.1/1.20.1.jar"),
    ]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def read_pack_order(log_path):
    order = None
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = LOG_RE.search(line)
            if m:
                order = [x.strip() for x in m.group(1).split(",")]
    return order


def find_latest_log(instance):
    logs = os.path.join(instance, "logs")
    cands = []
    for fn in os.listdir(logs):
        if fn in ("latest.log", "debug.log"):
            cands.append((os.path.getmtime(os.path.join(logs, fn)),
                          os.path.join(logs, fn)))
    return max(cands)[1] if cands else None


# ------------------------------------------------------------ сбор паков
class Pack:
    def __init__(self, name, roots):
        self.name = name
        self.roots = roots          # [(kind, path)]
        self._files = None

    def lang_files(self):
        """{namespace: {locale: [(kind, path, inner)]}}"""
        if self._files is not None:
            return self._files
        out = collections.defaultdict(lambda: collections.defaultdict(list))
        for kind, path in self.roots:
            if kind == "zip":
                try:
                    zf = zipfile.ZipFile(path)
                except Exception:
                    continue
                for n in zf.namelist():
                    m = LANG_RE.match(n)
                    if m:
                        out[m.group(1)][m.group(2)].append(("zip", path, n))
            else:
                base = os.path.join(path, "assets")
                if not os.path.isdir(base):
                    continue
                for ns in os.listdir(base):
                    ld = os.path.join(base, ns, "lang")
                    if not os.path.isdir(ld):
                        continue
                    for fn in os.listdir(ld):
                        if fn.endswith(".json"):
                            out[ns][fn[:-5]].append(("dir", path, f"assets/{ns}/lang/{fn}"))
        self._files = out
        return out


def build_packs(instance, order):
    rp_dir = os.path.join(instance, "resourcepacks")
    mods_dir = os.path.join(instance, "mods")
    mod_roots = {}
    for fn in sorted(os.listdir(mods_dir)):
        if fn.lower().endswith(".jar"):
            path = os.path.join(mods_dir, fn)
            for mid in _mod_ids(path):
                mod_roots.setdefault(mid, []).append(path)

    packs = []
    for name in order:
        roots = []
        if name.startswith("file/"):
            p = os.path.join(rp_dir, name[5:])
            if os.path.exists(p):
                roots.append(("zip", p) if p.endswith(".zip") else ("dir", p))
        elif name == "KubeJS Resource Pack [assets]":
            roots.append(("dir", os.path.join(instance, "kubejs", "assets")))
        elif name.startswith("mod/"):
            roots += [("zip", p) for p in mod_roots.get(name.split(":", 1)[-1].lower(), [])]
        elif name == "mod_resources":
            seen = set()
            for paths in mod_roots.values():
                for p in paths:
                    if p not in seen:
                        seen.add(p)
                        roots.append(("zip", p))
        elif name == "vanilla":
            vj = _find_vanilla_jar(instance)
            if vj:
                roots.append(("zip", vj))
        elif name == "ldlib":
            for paths in mod_roots.values():
                for p in paths:
                    try:
                        with zipfile.ZipFile(p) as zf:
                            for n in zf.namelist():
                                if n.endswith("ldlib-forge-1.20.1-1.0.42.jar"):
                                    tmp = os.path.join("/tmp", os.path.basename(n))
                                    with open(tmp, "wb") as g:
                                        g.write(zf.read(n))
                                    roots.append(("zip", tmp))
                                    break
                    except Exception:
                        pass
        elif name.startswith("resources/"):
            p = os.path.join(instance, "config", "openloader", "resources", name)
            if os.path.exists(p):
                roots.append(("zip", p))
        else:
            roots += [("zip", p) for p in mod_roots.get(name.lower(), [])]
        packs.append(Pack(name, roots))
    return packs


def load_lang_file(kind, path, inner):
    try:
        if kind == "zip":
            with zipfile.ZipFile(path) as zf:
                return json.loads(zf.read(inner).decode("utf-8"))
        with open(os.path.join(path, inner), encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        return {"__error__": f"{type(e).__name__}: {e}"}


def merge_locale(low_to_high, locale):
    """Карта локали, собранная так же, как это делает ClientLanguage.

    low_to_high — пакы от НИЗШЕЙ приоритетности к высшей;
    put перезаписывает, поэтому в конце побеждает высший приоритет.
    """
    merged, origin = {}, {}
    for pack in low_to_high:
        lf = pack.lang_files()
        for ns, locales in lf.items():
            if locale not in locales:
                continue
            for kind, path, inner in locales[locale]:
                data = load_lang_file(kind, path, inner)
                if not isinstance(data, dict):
                    continue
                for k, v in data.items():
                    merged[f"{ns}.{k}"] = v
                    origin[f"{ns}.{k}"] = pack.name
    return merged, origin


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", default=os.environ.get("LINGGANGO_INSTANCE"))
    ap.add_argument("--log", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--locale", default="ru_ru")
    args = ap.parse_args()

    instance = args.instance
    if not instance or not os.path.isdir(instance):
        raise SystemExit("не указан инстанс (--instance или LINGGANGO_INSTANCE)")
    log = args.log or find_latest_log(instance)
    order = read_pack_order(log)
    if not order:
        raise SystemExit(f"в логе {log} нет строки Reloading ResourceManager")

    packs = build_packs(instance, order)
    low_to_high = list(reversed(packs))     # packs[-1] = самый высокий приоритет

    en_map, _ = merge_locale(low_to_high, "en_us")
    loc_map, loc_origin = merge_locale(low_to_high, args.locale)
    final = dict(en_map)
    final.update(loc_map)                   # выбранная локаль перекрывает en_us

    print(f"лог: {log}")
    print(f"паков в цепочке: {len(packs)}")
    print(f"en_us: {len(en_map)} ключей")
    print(f"{args.locale}: {len(loc_map)} ключей")
    print(f"итоговая карта (что видит игрок): {len(final)} ключей")

    out = {"log": log, "order": order, "locale": args.locale,
           "en_us": en_map, "locale_map": loc_map, "final": final,
           "origin": loc_origin}
    dest = args.out or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "resolved_lang.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"записано: {dest}")


if __name__ == "__main__":
    main()
