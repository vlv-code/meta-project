# Руководство по участию в проекте (Contributing Guide)

[English](CONTRIBUTING.md) | [Русский](CONTRIBUTING.ru.md)

Мы приветствуем вклад в развитие фреймворка среды агентов для репозиториев (**Meta-Project**)!

Этот документ описывает структуру репозитория, правила добавления и модификации навыков/шаблонов, а также процесс отправки Pull Request.

---

## 1. Архитектурные принципы фреймворка

Любые изменения и новые навыки должны соответствовать базовым принципам архитектуры:
1. **Разгрузка контекста (No Context Bloat):** `AGENTS.md` содержит только ключевые инварианты, принципы-ориентиры (North Stars), декларацию стека и карту навигации. Динамические логи и детали выносятся в `.agents/project_knowledge/`.
2. **Неразрывная актуализация (Read + Opportunistic Refresh):** При обращении к срезам мета-знаний агент обязан верифицировать их и дополнять найденные пробелы.
3. **Безопасность (Non-Destructive Update):** Инициализирующие и синхронизирующие скрипты обязаны сохранять существующие данные пользователя (`observations.md`, кастомные инварианты) при повторном запуске.
4. **Машиночитаемые границы (Glob Boundaries):** Ограничения и зоны ответственности в `boundaries.md` формулируются строгими glob-паттернами.

---

## 2. Структура репозитория

```text
meta-project/
├── .github/                       # Шаблоны issues, PR и CI workflows
│   ├── ISSUE_TEMPLATE/
│   ├── pull_request_template.md
│   └── workflows/ci.yml
├── docs/                          # Архитектурные решения, отчеты тестов и роадмап
├── hooks/                         # Тонкие адаптеры хуков сред (см. hooks/README.md)
│   ├── dispatch.py
│   ├── hooks.json
│   ├── install.py
│   └── README.md
├── scripts/                       # Скрипты автоматизации и контроля границ
│   ├── check_boundaries.py
│   ├── compact_memory.py
│   ├── dist_battery.py
│   ├── handoff_channel.py
│   ├── inspect_meta_project.py
│   ├── manage_reports.py
│   ├── record_obs.py
│   ├── record_step.py
│   ├── sync_dist_branch.py
│   ├── sync_templates.py
│   ├── triage_incident.py
│   ├── update_meta_project.py
│   ├── verify_identity.py
│   └── _*.py                      # приватные stdlib-помощники, импортируемые скриптами выше
├── skills/                        # Каталог автономных навыков (12 навыков)
│   ├── decommission-meta-project/
│   ├── ground-meta-project/
│   ├── init-meta-project/
│   ├── manage-meta-project/
│   ├── record-observation/
│   ├── relaunch-team/
│   ├── relay-handoff/
│   ├── scan-meta-project/
│   ├── sync-architecture/
│   ├── triage-incident/
│   ├── tune-meta-project/
│   └── update-meta-project/
├── templates/                     # Эталонные шаблоны для развертывания
│   ├── AGENTS.md
│   ├── global/
│   │   └── AGENTS.md
│   ├── project_knowledge/
│   │   ├── architecture.md
│   │   ├── boundaries.md
│   │   ├── observations.md
│   │   ├── tasks.md
│   │   └── weak_spots.md
│   ├── team/
│   │   ├── profile.md
│   │   ├── notes.md
│   │   └── system_prompt.md
│   ├── reports/                   # Канонические схемы отчетов init/manage/update/tune
│   └── release_manifest.json
├── plugin.json                    # Манифест Agent Plugins
├── hooks.json                     # Нативный корневой манифест хуков плагина Antigravity
├── .claude-plugin/                # Манифесты плагина и маркетплейса Claude Code
├── .cursor-plugin/                # Манифест плагина Cursor
├── gemini-extension.json          # Манифест расширения Gemini CLI
└── tests/                         # Автоматические тесты целостности структуры и метаданных
```

---

## 3. Разработка и стандарты

### Добавление или изменение навыков (`skills/`)
- Каждый навык хранится в отдельной папке `skills/<skill-name>/SKILL.md`.
- Файл `SKILL.md` обязан содержать валидный YAML frontmatter с полями `name` и `description`:
  ```markdown
  ---
  name: <skill-name>
  description: >-
    Четкое описание того, когда и для чего вызывается навык.
  ---
  ```
- Обязательные разделы тела навыка (все двенадцать навыков используют ровно эти английские заголовки):
  - `## When to invoke skill`
  - `## Execution steps` (пошаговый алгоритм с контрольными точками).

### Модификация шаблонов (`templates/`)
- Шаблоны `templates/AGENTS.md` и `templates/project_knowledge/*.md` должны оставаться лаконичными и не содержать специфики одного конкретного фреймворка или языка.
- Плейсхолдеры оформляются в формате `{{VARIABLE_NAME}}`.

**Политика версионирования:** `1.0.0-alpha.*` — ломающие изменения допустимы в любой момент (до-контрактная фаза). `1.0.0-beta.*` — обратная совместимость внутри beta-линии является заявленной целью; ломающие изменения вносятся только при переходе на следующую минорную серию (`1.0.0-beta.N` → `1.1.0-alpha.1`, никогда как патч или пре-релизный бамп внутри `1.0.0-beta.*`), каждое — с заметкой о миграции. `>=1.0.0` — строгое семантическое версионирование (SemVer).

---

## 4. Локальная проверка (Тестирование)

Перед созданием коммита запустите локальные тесты целостности репозитория (не требуют внешних зависимостей):

```bash
python -m unittest discover -s tests -p "test_*.py"

# Быстрый параллельный прогон по всем доступным ядрам (те же тесты, меньше времени):
python tests/run_parallel.py
```

Все тесты должны завершаться со статусом `OK`.

---

## 5. Процесс внесения изменений (PR Workflow)

1. Создайте тематическую ветку от `dev` (ADR #23: `dev` — интеграционная ветка; `main` — производная дистрибутивная, синхронизируется автоматически — не указывайте её в PR):
   - `feat/<название-фичи>` для новых возможностей и навыков.
   - `fix/<описание-исправления>` для исправления багов в шаблонах/навыках.
   - `docs/<тема>` для документации и отчетов.
2. Сделайте осмысленные атомарные коммиты по конвенции Conventional Commits:
   - `feat: add in-memory synthesis flush to init-meta-project`
   - `fix: correct glob pattern in boundaries template`
   - `docs: update empirical test report`
3. Убедитесь, что локальные тесты проходят.
4. Откройте Pull Request в ветку `dev`, заполнив стандартный шаблон PR; мейнтейнеры вливают его туда, а sync-workflow автоматически зеркалирует дистрибутивный контент в `main`.
5. Дождитесь успешного прохождения проверки в GitHub Actions.

> **Примечание для контрибьюторов:** ветка разработки (`dev`) несёт живую агентную установку мейнтейнеров — `.agents/team/*/notes.md` и `.agents/project_knowledge/observations.md` намеренно содержат внутреннюю историю агентных рабочих процессов мейнтейнеров (dogfooding by design; это видно на форке). Ветка `main` поставляется без `.agents/`.
