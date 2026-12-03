"""Пробное обращение к API перевода: короткий запрос + ретрай на перегрузку.

    python3 probe_api.py            # сырые пробы DeepSeek и Google
    python3 probe_api.py --full     # плюс полный путь через DeepSeekBackend
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import requests  # noqa: E402

SAMPLE = [
    "Master Culinary",
    "Experience Obelisk",
    "A nightmare can only lose so much health each second!",
]

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def key_deepseek() -> str:
    for name in (".deepseek_key", ".deepseek_key2", ".deepseek_key3", ".deepseek_key4",
                 ".deepseek_key5", ".deepseek_key6", ".deepseek_key7"):
        p = HERE / name
        if p.exists():
            k = p.read_text(encoding="utf-8").strip()
            if k:
                return k
    import os
    return (os.environ.get("HMS_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or "").strip()


def probe_deepseek(lines, attempts=4, base_sleep=8):
    key = key_deepseek()
    if not key:
        print("DeepSeek: ключа нет — пропускаем")
        return None
    body = {
        "model": "deepseek-v4.1-flash-free",
        "messages": [
            {"role": "system", "content": "Переведи английские строки на русский. "
                                          "Верни JSON-объект {\"translations\": [...]}. "
                                          "Не меняй разметку, плейсхолдеры и коды."},
            {"role": "user", "content": "Строк: %d.\n%s" % (
                len(lines), json.dumps(lines, ensure_ascii=False))},
        ],
        "temperature": 0.1,
        "max_tokens": 1024,
        "stream": False,
        "thinking": {"type": "disabled"},
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "User-Agent": UA}
    sess = requests.Session()
    sess.headers.update(headers)
    for attempt in range(1, attempts + 1):
        t0 = time.time()
        try:
            r = sess.post("https://100milionseek.top/v1/chat/completions",
                          json=body, timeout=120)
            dt = time.time() - t0
            print(f"  попытка {attempt}: HTTP {r.status_code} за {dt:.1f} с")
            if r.status_code == 200:
                data = r.json()
                content = data["choices"][0]["message"].get("content") or ""
                usage = data.get("usage", {})
                print(f"    ответ: {content[:400]}")
                print(f"    usage: {usage}")
                return content
            print(f"    тело: {r.text[:300]}")
            if r.status_code in (401, 403):
                print("    ключ отвергнут — дальнейшие попытки бессмысленны")
                return None
            if r.status_code in (429, 500, 502, 503, 504, 520, 521, 522, 523, 524):
                sleep = min(60, base_sleep * attempt) + random.uniform(0, 3)
                print(f"    перегрузка/временная ошибка — пауза {sleep:.1f} с")
                if attempt < attempts:
                    time.sleep(sleep)
                continue
            return None
        except Exception as exc:  # noqa: BLE001
            dt = time.time() - t0
            print(f"  попытка {attempt}: исключение {exc} через {dt:.1f} с")
            if attempt < attempts:
                time.sleep(base_sleep * attempt)
    return None


def probe_google(lines):
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA})
    t0 = time.time()
    try:
        r = sess.get("https://translate.googleapis.com/translate_a/single",
                     params={"client": "gtx", "sl": "en", "tl": "ru", "dt": "t",
                             "q": "\n".join(lines)}, timeout=60)
        dt = time.time() - t0
        print(f"  HTTP {r.status_code} за {dt:.1f} с")
        if r.status_code == 200:
            data = r.json()
            print(f"    ответ: {''.join(s[0] for s in data[0] if s and s[0])!r}")
            return True
        print(f"    тело: {r.text[:200]}")
    except Exception as exc:  # noqa: BLE001
        print(f"  исключение: {exc}")
    return False


def probe_backend():
    """Полный путь: DeepSeekBackend + разбор ответа."""
    from deepseek_backend import DeepSeekBackend
    try:
        be = DeepSeekBackend()
    except Exception as exc:  # noqa: BLE001
        print(f"  не удалось создать бэкенд: {exc}")
        return
    t0 = time.time()
    try:
        out = be.translate_batch(SAMPLE)
        print(f"  переведено {len(out)} строк за {time.time() - t0:.1f} с")
        for src, ru in zip(SAMPLE, out):
            print(f"    {src!r}\n      → {ru!r}")
    except Exception as exc:  # noqa: BLE001
        print(f"  ошибка бэкенда: {exc}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="добавить прогон через DeepSeekBackend")
    args = ap.parse_args()

    print("== DeepSeek (100milionseek.top) ==")
    probe_deepseek(SAMPLE)
    print("\n== Google (translate.googleapis.com) ==")
    probe_google(SAMPLE)
    if args.full:
        print("\n== Полный путь DeepSeekBackend ==")
        probe_backend()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
