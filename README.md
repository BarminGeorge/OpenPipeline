# OpenPipeline

ИИ-агенты берут задачи из GitHub Issues, пишут код, проверяют PR и исправляют замечания. Метки GitHub передают работу следующей роли. Визуальные изменения и финальные PR эпиков принимает человек.

## Быстрый старт

Один раз установи команду из корня этого репозитория. В Windows PowerShell выполни `./install-global.ps1`. В Linux или macOS скопируй `bin/openpipeline` в каталог из `PATH` командой `install -m 755 bin/openpipeline ~/.local/bin/openpipeline`. Нужен Bash 4+.

Из любой папки целевого Git-проекта запусти команду.

```bash
openpipeline init
```

[Инициализатор](OpenPipeline/initializer/role.md) установит недостающие Git, jq и GitHub CLI через winget, brew или apt-get и загрузит шаблон из main. Для запуска без установки пакетов используй `openpipeline init --no-install`.

Название проекта, ветка, логин GitHub и доступные адаптеры определяются автоматически. Чтобы дополнить настройки после входа в GitHub, запусти `openpipeline setup --html --detect`.

Открой **OpenPipeline/setup.html** в браузере. На панели видны готовность проекта, настройки и следующий шаг. Добавь в Git каталог OpenPipeline вместе с файлами `.managed` и `.version`.

| Команда | Действие |
|---|---|
| `openpipeline status` | Сверить версию с main и обновить панель |
| `openpipeline update` | Обновить шаблон с сохранением локальных правок |
| `openpipeline setup` | Добавить адаптеры и подключить Orca |

Сводки в GitHub включены по умолчанию. Отключить публикацию можно командой `openpipeline config set monitoring.publish false`.

[Настройка и роли](OpenPipeline/README.md) · [Адаптеры](OpenPipeline/harness/README.md) · [События](OpenPipeline/rules/events.md) · [Разработка](CONTRIBUTING.md) · [MIT](LICENSE)
