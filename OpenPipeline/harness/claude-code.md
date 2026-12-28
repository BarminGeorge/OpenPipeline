# Claude Code

Настройки и определения агентов хранятся в `OpenPipeline/harness/runtime/claude/`. Из корня проекта передай их при запуске.

```bash
runtime=OpenPipeline/harness/runtime/claude
claude --settings "$runtime/settings.json" --agents "$(cat "$runtime/agents.json")" --agent reviewer \
  "Выполни OpenPipeline/pipeline brief 12 --role reviewer и сделай ревью."
```

Бриф даёт пути к исходным инструкциям и скиллам. Настройки подключают PreToolUse-хук для защищённых файлов и основной ветки.
