# Code Wallpaper

Шпалери у стилі термінала з шістьма колонками підказок для Linux, macOS, Git, Docker і CI/CD. Формат — 3456 × 2160 (16:10). Поруч із правою колонкою системних показників є команди PM2 для застосунків Node.js, клавіші macOS і навігація в tmux.

У блоці tmux послідовності починаються з `Ctrl+A`, як у прикладі `~/.tmux.conf` на шпалерах. Якщо у вас стандартна конфігурація tmux, починайте з `Ctrl+B`. Клавіші `|`, `-`, `h` і `l` задані в прикладі конфігурації.

![Шпалери Code Wallpaper](variants/dev-team-wallpaper.png)

Усі готові шпалери зібрано в папці [`variants/`](variants/). Оригінал доступний у [PNG](variants/dev-team-wallpaper.png), [JPEG](variants/dev-team-wallpaper.jpg) і [PNG з прозорим фоном](variants/dev-team-wallpaper-transparent.png).

## HTML-заставка

Відкрийте [`variants/index.html`](variants/index.html) локально або вкажіть цей файл у програмі заставки. П’ять прозорих шпалер змінюються по колу кожні 10 хвилин. Зображення пропорційно вписується у вікно й зберігає прозорий фон.

## Жива заставка з показниками macOS

Локальний сервіс показує завантаження процесора, оцінку доступної пам’яті, місце на диску й час роботи Mac. У передостанній колонці також є список процесів за навантаженням CPU та графік вхідного й вихідного мережевого трафіку. Показники оновлюються кожні 20 секунд.

Запустіть `node live-wallpaper/server.mjs` із кореня проєкту й відкрийте [http://127.0.0.1:8765/](http://127.0.0.1:8765/) у браузері або Plash. Повзунок **Opacity** у нижній стрічці регулює непрозорість фону під текстом.

Вимоги до запуску й налаштування керування зі SwiftBar описані в [документації локального сервісу](live-wallpaper/README.md).

## Тематичні шпалери

Усі варіанти використовують шестиколонковий макет оригіналу й мають роздільність 3456 × 2160. У кожному PNG тематичні панелі поєднано зі спільними довідковими блоками. Поруч лежить JSON із групами підказок і парами `["команда або клавіші", "опис"]`.

| Тема | Шпалери | Прозора копія | Набір |
| --- | --- | --- | --- |
| Python | [PNG](variants/python.png) | [PNG](variants/python-transparent.png) | [JSON](variants/python.json) |
| Node.js, npm, TypeScript і PM2 | [PNG](variants/nodejs.png) | [PNG](variants/nodejs-transparent.png) | [JSON](variants/nodejs.json) |
| Linux і термінал | [PNG](variants/linux-terminal.png) | [PNG](variants/linux-terminal-transparent.png) | [JSON](variants/linux-terminal.json) |
| Клавіатурні скорочення macOS | [PNG](variants/macos-shortcuts.png) | [PNG](variants/macos-shortcuts-transparent.png) | [JSON](variants/macos-shortcuts.json) |

Після редагування JSON згенеруйте один варіант або всі одразу.

```sh
python3 build_wallpaper.py --variant python
python3 build_wallpaper.py --all-variants
```

Додайте `--transparent`, щоб згенерувати копії з прозорим фоном і суфіксом `-transparent.png`.

## Як згенерувати шпалери

Потрібні Python 3.8+, Pillow, Chrome або Chromium і три TTF-файли JetBrains Mono: Regular, Medium та Bold. За замовчуванням генератор шукає шрифти в `~/Library/Fonts`. Якщо вони в іншій папці, вкажіть її через `WALLPAPER_FONT_DIR`. Шлях до браузера можна вказати через `WALLPAPER_CHROME`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install 'Pillow>=10'
python build_wallpaper.py
```

Після запуску в `variants/` з'являться `wallpaper.html` для попереднього перегляду та оновлені PNG і JPEG.

## Як додати підказку

1. Відкрийте [`build_wallpaper.py`](build_wallpaper.py). Виберіть список за темою, наприклад `PM2`, `MAC_SHORTCUTS`, `TMUX_KEYS` або `GITFLOW`.
2. Додайте пару «команда, короткий опис», наприклад `("git diff --cached", "review staged changes")`.
3. Запустіть `python build_wallpaper.py` і відкрийте зображення в масштабі 100%. Якщо генератор повідомив, що бракує ширини, скоротіть команду або опис. Якщо бракує висоти, приберіть повтори або перенесіть частину рядків у менш щільну колонку.

Для нової секції додайте окремий список і підключіть його в `build_columns()` за зразком `Docker Diagnostics`. Передайте його до `rows_kv()`, використайте `len()` для кількості рядків і `kv_width()` для перевірки ширини.

## Що можна покращити далі

- Додати окремий макет 16:9 і перевіряти в Chrome, що найдовші рядки й нижні панелі вміщуються в обох форматах.
