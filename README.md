# OpenPipeline

ИИ-агенты берут задачи из GitHub Issues, пишут код, проверяют PR и исправляют замечания. Метки GitHub передают работу следующей роли. Визуальные изменения и финальные PR эпиков принимает человек.

## Установка

Нужны Bash 4+, Git, `curl`, `jq` и GitHub CLI (`gh`). В любой папке целевого Git-репозитория выполни в Bash или Git Bash.

```bash
curl -fsSL https://raw.githubusercontent.com/BarminGeorge/OpenPipeline/main/OpenPipeline/update.sh | bash
```

Из корня проекта запусти мастер.

```bash
bash OpenPipeline/pipeline setup
```

Выбери адаптер, режим проверок и подключение [Orca](OpenPipeline/harness/orca.md). Открой **`OpenPipeline/setup.html`** в браузере. Там есть чек-лист, результаты диагностики и команды для копирования.

Настройки хранятся в `pipeline.config.json`. Проверь логин `human` и ветку `default_branch`. По умолчанию [мониторинг](OpenPipeline/monitoring.md) публикует сводку в GitHub. Чтобы отключить публикацию, выполни `bash OpenPipeline/pipeline config set monitoring.publish false`.

## Проверка и обновление

```bash
bash OpenPipeline/pipeline setup --check
bash OpenPipeline/pipeline update
```

Добавь `OpenPipeline/.managed` в Git вместе с панелью. Обновление сохраняет локальные правки. Снова собрать панель из конфига можно командой `bash OpenPipeline/pipeline setup --html`.

[Настройка и роли](OpenPipeline/README.md) · [Адаптеры](OpenPipeline/harness/README.md) · [События](OpenPipeline/rules/events.md) · [Разработка](CONTRIBUTING.md) · [MIT](LICENSE)
