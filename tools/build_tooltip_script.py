"""Сборка KubeJS-переводчика тултипов.

Скрипт кладётся в kubejs/client_scripts/ru_tooltip_translator.js и переводит
подсказки предметов прямо в игре: KubeJS → Architectury → Forge
ItemTooltipEvent (срабатывает внутри ItemStack#getTooltipLines, поэтому
перевод виден и в инвентаре, и в JEI/REI).

Словарь: work/ui_strings_ru.json (строки из Java-кода модов)
       + work/pack_script_ru.json (строки из скриптов самого пака)

Запуск: python3 build_tooltip_script.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from paths import INSTANCE, WORK_DIR  # noqa: E402

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
KUBE = INSTANCE / "kubejs" / "client_scripts"

HEADER = """// ===========================================================================
// Русский перевод подсказок (тултипов) модов — модпак Linggango.
//
// СГЕНЕРИРОВАНО АВТОМАТИЧЕСКИ: linggango/workspace/build_tooltip_script.py
// Правь переводы в work/ui_strings_ru.json и work/pack_script_ru.json,
// потом запусти build_tooltip_script.py заново.
//
// Как это работает:
//   KubeJS -> Architectury -> Forge ItemTooltipEvent.
//   Forge стреляет этим событием прямо внутри ItemStack#getTooltipLines,
//   поэтому перевод работает и в инвентаре, и в JEI/REI, и в подсказках мира.
//
// Неизвестные английские строки пишутся в лог клиента с пометкой [RU-TT] —
// их можно достать офлайн и добавить в словарь.
// ===========================================================================

// Фабрика компонентов. Не затеняем KubeJS-глобальный Component;
// сырой класс держим отдельно как запасной путь.
var ComponentCls = null
try {
  ComponentCls = Java.loadClass('net.minecraft.network.chat.Component')
} catch (e) {
  ComponentCls = null
}

// Создать компонент-литерал. Возвращает null, если ни один путь не сработал.
function literalNode(ru) {
  try {
    if (typeof Component !== 'undefined' && Component && Component.literal) {
      var c = Component.literal(ru)
      if (c !== null && c !== undefined) return c
    }
  } catch (e) { /* пробуем сырой класс */ }
  try {
    if (ComponentCls !== null) {
      var c2 = ComponentCls.literal(ru)
      if (c2 !== null && c2 !== undefined) return c2
    }
  } catch (e) { /* нет */ }
  return null
}

function withStyle(node, style) {
  if (node === null) return null
  try { node.setStyle(style) } catch (e) { /* оставляем без стиля */ }
  return node
}

function componentAvailable() {
  try { if (typeof Component !== 'undefined' && Component && Component.literal) return true } catch (e) {}
  return ComponentCls !== null
}

var RU_SEEN = {}

// шаблон строки: числа и плейсхолдеры (%s, %d, %1$s) заменяем меткой,
// чтобы одна и та же фраза подходила при любых значениях
function templateOf(text) {
  return text.replace(/\\d+(?:\\.\\d+)?|%\\d*\\$?[a-zA-Z]|%[a-zA-Z]/g, '\\u0001')
}

function ruOf(text) {
  if (!text) return null
  var r = RU_DICT[text]
  if (r !== undefined && r !== null && r !== '' && r !== text) return r
  // запасной путь: то же предложение, но с другими числами/плейсхолдерами
  var t = templateOf(text)
  var rt = RU_TEMPLATES[t]
  if (rt === undefined || rt === null || rt === '') return null
  return substituteNumbers(text, rt)
}

// переносит значения из показавшейся строки в перевод
function substituteNumbers(src, ru) {
  var nums = src.match(/\\d+(?:\\.\\d+)?/g)
  if (!nums) return ru
  var i = 0
  return ru.replace(/%\\d*\\$?[a-zA-Z]|\\d+(?:\\.\\d+)?/g, function (m) {
    return i < nums.length ? nums[i++] : m
  })
}

function looksEnglish(text) {
  if (!text || text.length < 5) return false
  if (/[\\u0430-\\u044f\\u0451\\u0410-\\u042f\\u0401]/.test(text)) return false
  return /[A-Za-z]{3}/.test(text)
}

function report(text) {
  if (RU_SEEN[text]) return
  RU_SEEN[text] = true
  console.info('[RU-TT] ' + text)
}

// Переводит один компонент. Возвращает объект { node, translated, matched }:
//   node      — новый компонент (или null, если возвращать нечего)
//   translated — была ли реально выполнена замена (целиком или в кусочках)
//   matched    — есть ли перевод в словаре (даже если компонент не создать)
// Сам по себе НИЧЕГО не пишет в лог: о решении пишет вызывающий код.
function translateComponent(c) {
  var s = c.getString()
  var ru = ruOf(s)
  var can = componentAvailable()

  // Целиком переводится?
  if (ru !== null && can) {
    var node = withStyle(literalNode(ru), c.getStyle())
    if (node !== null) return { node: node, translated: true, matched: true }
  }

  // строка могла быть собрана из кусочков (siblings)
  var sibs = null
  try {
    sibs = c.getSiblings()
  } catch (e) {
    sibs = null
  }
  var count = 0
  if (sibs !== null) {
    try {
      count = (typeof sibs.size === 'function') ? sibs.size() : sibs.length
    } catch (e) {
      count = 0
    }
  }
  var translatedSibling = false
  if (count > 0 && can) {
    for (var j = 0; j < count; j++) {
      var sc = sibs.get(j)
      if (sc === null || sc === undefined) continue
      var ss = sc.getString()
      var sru = ruOf(ss)
      if (sru !== null) {
        var snode = withStyle(literalNode(sru), sc.getStyle())
        if (snode !== null) {
          try { sibs.set(j, snode); translatedSibling = true } catch (e) { /* оставляем как есть */ }
        }
      }
    }
  }

  return {
    node: null,
    translated: translatedSibling,
    matched: ru !== null || translatedSibling,
    fullMatched: ru !== null
  }
}

ItemEvents.tooltip(function (event) {
  event.addAdvancedToAll(function (item, advanced, lines) {
    try {
      for (var i = 0; i < lines.size(); i++) {
        var c = lines.get(i)
        var res = translateComponent(c)
        if (res.node !== null) {
          lines.set(i, res.node)
        }
        // Пишем в лог только реально непереведённые строки.
        if (!res.matched && !res.translated) {
          var s = c.getString()
          if (looksEnglish(s) && ruOf(s) === null) report(s)
        }
      }
    } catch (e) {
      console.error('[RU-TT] ошибка при переводе: ' + e)
    }
  })
})
"""


def load_dict() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in ("ui_strings_ru.json", "pack_script_ru.json", "runtime_missing_ru.json",
                 "ui_strings_manual_ru.json"):
        p = WORK / name
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        for k, v in data.items():
            if not k or not v or k == v:
                continue
            out[k] = v
    return out


def template_of(text: str) -> str:
    """Шаблон строки: числа и плейсхолдеры заменяются меткой."""
    return re.sub(r"\d+(?:\.\d+)?|%\d*\$?[a-zA-Z]|%[a-zA-Z]", "\u0001", text)


def main() -> int:
    d = load_dict()
    templates: dict[str, str] = {}
    for k, v in d.items():
        t = template_of(k)
        if t not in templates:
            templates[t] = v
    body = ("var RU_DICT = " + json.dumps(d, ensure_ascii=False, indent=0) + "\n\n"
            "var RU_TEMPLATES = " + json.dumps(templates, ensure_ascii=False, indent=0) + "\n")
    text = HEADER + "\n" + body
    out = KUBE / "ru_tooltip_translator.js"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    mirror = HERE / "generated_ru_tooltip_translator.js"
    mirror.write_text(text, encoding="utf-8")
    print(f"словарь: {len(d)} строк, шаблонов: {len(templates)}")
    print(f"записан: {out}  ({out.stat().st_size} байт)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
