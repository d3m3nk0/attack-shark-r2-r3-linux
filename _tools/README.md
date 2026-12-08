# _tools — кот, иконка, снимки для документации

Здесь лежит всё, что рисует кота и иконку. Готовые файлы уже собраны и
лежат в `../r2-linux/icons/`, поэтому запускать эти скрипты нужно только
если хочется поменять картинку.

Нужен Python 3 с Pillow:

```bash
python3 -m pip install pillow
```

## Заменить кота

1. Возьмите новую картинку: кот на светлом фоне (как `cat-source.png`).
2. Из корня проекта:

```bash
python3 _tools/make_mascot.py --source новый-кот.png --save-source --preview
python3 _tools/make_icon.py   --source новый-кот.png     # если нужна и иконка
```

`--save-source` запоминает картинку как `cat-source.png` — в следующий раз
хватит `python3 _tools/make_mascot.py`.
`--preview` собирает `mascot-preview.png`: тёмная и светлая тема, фон окна
и боковая панель — по нему сразу видно, не срезаются ли свечение и тень.

Готовые PNG появятся в `../r2-linux/icons/` (16…560 px и `.ico`), их и берёт
окно. Если у новой картинки другая поза, поправьте в `make_mascot.py`:

* `HEAD_REL` — рамка головы для иконки (доли от вырезанного кота);
* `EYES_REL` — центры, полуоси и наклон глаз (тоже в долях).

## Проверка ярлыков без Linux

`test_shortcut.py` подставляет временный HOME и притворяется Linux —
проверяет, что `r2shortcut.py` пишет `.desktop`, иконки и умеет удалять:

```bash
python3 _tools/test_shortcut.py
```

## Снимки для README

`make_docs_shots.py` запускает `r2gui.py --demo` и кладёт снимки в
`../r2-linux/docs/screenshots/` (нужен Windows: снимает окно PrintWindow).
