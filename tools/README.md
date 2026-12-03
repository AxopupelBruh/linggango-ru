# Инструменты перевода

Скрипты, которыми сделан перевод Linggango. Это рабочий конвейер, а не
разовые правки: каждый шаг можно повторить на текущей версии сборки.

## Как запускать

Скрипты ждут инстанс сборки. Путь берётся из трёх источников по порядку:

1. переменная окружения `LINGGANGO_INSTANCE`;
2. файл `instance.path` рядом со скриптами (одна строка с путём);
3. значение по умолчанию из `paths.py`.

```bash
export LINGGANGO_INSTANCE="/путь/к/папке/сборки"
python3 paths.py     # покажет, куда смотрит скрипт
```

## Конвейер

```bash
# 1. разведка: что вообще есть в сборке
python3 collect.py                       # строки из Java-кода модов
python3 collect_extra.py                 # строки из конфигов и скриптов пака
python3 fill_lang_gap.py                 # чего не хватает в словарях

# 2. перевод (нужен ключ DeepSeek в .deepseek_key или DeepL в .deepl_key)
python3 run.py --source mods --out mods_ru
python3 translate_ui_deepseek.py         # интерфейсные строки
python3 translate_runtime_missing.py     # строки из лога игры

# 3. чистка перевода
python3 polish_ru.py                          # обрывы текста, «ты/вы»
python3 repair_markup.py                      # §-коды, плейсхолдеры
python3 fix_zwnj.py                           # неразрывные пробелы
python3 audit_translation.py                  # кальки, числа, плейсхолдеры, обрывы

# 4. сборка
python3 build_resourcepack.py                # → resourcepacks/zz_linggango_ru.zip
python3 fix_books.py build                   # → датапак с книгами в данжах
python3 build_tooltip_script.py              # → kubejs/client_scripts/ru_tooltip_translator.js

# 5. проверка
python3 verify_all.py                        # → «ВСЁ ОК»
python3 verify_pack.py                       # полнота lang-файлов пака
python3 audit_font_coverage.py               # символы без глифа в шрифте игры
python3 audit_terms.py                       # разнобой терминов

# 6. публикация
python3 publish_release.py --push            # собрать и залить репозиторий
python3 build_release_archive.py             # → release/linggango-ru-v6.7.0.zip
```

## Обновление под новую сборку

Когда автор обновил сборку, перевод надо пересобрать под новый набор модов.
Отдельный конвейер для этого — он не трогает старый инстанс:

```bash
NEW=~/.local/share/gdlauncher_carbon/data/instances/Linggango1/instance
OLD=~/.local/share/gdlauncher_carbon/data/instances/Linggango/instance
WS=~/.../linggango/workspace

# 1. что изменилось и каких строк не хватает
python3 extract_update_strings.py \
  --instance "$NEW" --old-instance "$OLD" \
  --old-quests "$WS/backup/quests_original" --out "$WS/work"
#   → work/mods_new.json, work/quests_new.json, work/reuse.json, work/*_gap.json

# 2. перевод через MiniMax M3.1 Flash (аккаунты mm, параллельно)
./run_translate_parallel.sh mods_new 7          # шарды по аккаунтам
./run_translate_parallel.sh quests_new 14
python3 merge_states.py quests_new              # собрать состояния воркеров
python3 make_retry_source.py quests_new         # отклонённые → на повтор
python3 manual_fix_untranslated.py              # бренды и форматы вручную

# 3. влить в словари и применить
python3 apply_translations.py                   # → work/*_ru.json и data/
python3 fix_zwnj_new_build.py                   # ZWNJ по новому оригиналу
LINGGANGO_INSTANCE="$NEW" LGQ_BACKUP="$WS/backup/quests_original_new" \
  python3 apply_quests.py                       # квесты + обратная шифровка

# 4. пересборка и деплой
LINGGANGO_INSTANCE="$NEW" python3 build_resourcepack.py
LINGGANGO_INSTANCE="$NEW" python3 build_tooltip_script.py
LINGGANGO_INSTANCE="$NEW" python3 fix_books.py build
python3 deploy_to_instance.py                   # пак, скрипты, options.txt
```

### Перевод через `mm run`

Вместо DeepSeek/Google используется локальная модель через аккаунты `mm`:

```bash
python3 probe_api.py                 # проверить, что API отвечает
python3 translate_via_mcode.py --source quests_new --limit 1   # один чанк
./run_translate_parallel.sh quests_new 14                      # параллельно
```

Каждый ответ валидируется: число переводов, плейсхолдеры `%s`/`%d`, `§`-коды
и теги `<grad>`/`<shadow>`. Что не сошлось — возвращается в очередь.
Состояние лежит в `work/mm_state_<source>_w<аккаунт>_<шард>.json`,
поэтому прерванный процесс продолжается с докачкой.

> ⚠️ Пак, KubeJS-скрипт и квесты читаются игрой **при старте клиента** —
> после замены файлов нужен перезапуск игры.

## Как устроен сборщик ресурспака

Главное правило, из-за которого всё ломается чаще всего:

> **Lang-файлы всех ресурспаков сливаются ключ за ключом в одну общую карту
> переводов.** Файл пака не заменяет файл мода целиком, а дополняет его
> по ключам; при этом карта **глобальная** — ключ не хранит свой namespace,
> поэтому одинаковый ключ в двух namespace-файлах — это конфликт, и побеждает
> тот, чей namespace обработан позже.

Поэтому `build_resourcepack.py` пишет в каждый неймспейс **объединение всех
источников**, которые видны в игре:

1. `assets/<ns>/lang/ru_ru.json` из jar-ов модов;
2. пак KubeJS — `kubejs/assets/<ns>/lang/ru_ru.json`;
3. пак serilum — `data/serilum/translations/assets/<ns>/lang/ru_ru.json`;
4. чужие локализации — `MPLOCmods.zip` (только для модов, что есть в сборке);
5. наши переводы — поверх.

Плюс ещё одно правило, из-за которого перевод пропадает целиком: **битый JSON
в одном паке роняет весь namespace.** Если у мода невалидный `ru_ru.json`,
игра отбрасывает ru_ru-файл этого namespace целиком — вместе с нашим. Поэтому
все lang-файлы пака проверяются тем же парсером, что и игра (Gson).

Снимок пункта 4 лежит в `data/mploc_ru.json`: сборка повторится, даже если
пака-источника не окажется на диске. Сам `MPLOCmods` в игре больше не нужен.

Модуль `lang_sources.py` отвечает за сбор источников, `build_resourcepack.py` —
за то, как из них получается финальный файл.

## Что важно не сломать

- **§-коды, плейсхолдеры (`%s`, `%d`, `$(item)`), теги и id** маскируются
  токенами до перевода и возвращаются на место после. Никогда не отдавай их
  переводчику.
- **Ванильный `ru_ru`** (8 799 ключей) встроен в пак. Он **дополняет**
  ванильный файл ключ за ключом, а не заменяет его, — в 1.20.1 слияние
  поключевое.
- **Шрифт** `assets/minecraft/font/default.json` в стеке ресурспаков один на
  всех: побеждает тот, что **ниже** в списке, то есть наш. Сборщик собирает
  в него bitmap-провайдеры всех модов — иначе иконки brutality, simplyswords
  и bbb превращаются в квадраты.
- **Квесты зашифрованы** ключом из констант мода `linggango_tweaks` (формат
  `LGQ1:`). Правка — через `lgq_crypt.py`, шифрование сохраняется.
- **Jar-файлы модов не патчатся.** Весь перевод — во внешних слоях: ресурспак,
  датапак, скрипты. Иначе перевод пропадёт при обновлении сборки.

## Ключи API

Лежат в `tools/.deepl_key*`, `.deepseek_key*`, `.gemini_key`. В репозиторий
не попадают — сборщик релиза вырезает их и проверяет результат.
