# Фреймворк среды агентов для репозиториев (Meta-Project)

[English](README.md) | [Русский](README.ru.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.10+](https://img.shields.io/badge/Python-3.10%2B-brightgreen.svg)](https://www.python.org/)
[![Status: Alpha](https://img.shields.io/badge/Status-1.0.4-orange.svg)](CHANGELOG.md)
[![CI](https://github.com/vlv-code/meta-project/actions/workflows/ci.yml/badge.svg)](https://github.com/vlv-code/meta-project/actions/workflows/ci.yml)
[![Boosty](https://img.shields.io/badge/Donate-Boosty-F15F2C.svg)](https://boosty.to/oovlvoo)
[![USDT TON](https://img.shields.io/badge/Donate-USDT%20TON-26A17B.svg)](#поддержать-проект)

<!-- META-PROJECT:ENTRY:BEGIN -->
[![Built with Meta-Project](https://img.shields.io/badge/Built%20with-Meta--Project-blueviolet)](https://github.com/vlv-code/meta-project)

Agent instructions: [AGENTS.md](AGENTS.md) | Policy: [.agents/project_knowledge/boundaries.md](https://github.com/vlv-code/meta-project/blob/dev/.agents/project_knowledge/boundaries.md)  
*To inspect, configure, or adapt your environment, run `python scripts/inspect_meta_project.py` or invoke the `init-meta-project` skill.*
<!-- META-PROJECT:ENTRY:END -->

Система организации контекста и разделения ответственности между постоянными правилами (`AGENTS.md`), целевыми срезами мета-знаний (`project_knowledge/`) и процедурными навыками (`skills/`) в Google Antigravity и совместимых агентных средах.

**Память проекта для ИИ-агентов.** В новом чате агент восстанавливает задачу по решениям, результатам проверок и дальнейшим шагам, записанным в репозитории. В [быстром старте](https://vlv-code.github.io/meta-project/?lang=ru#quickstart) есть готовые запросы для установки плагина и настройки проекта. После второго шага можно работать с одним агентом. Команду подключайте по желанию.

**Основа для ваших правил.** Meta-Project отражает личный опыт автора и продолжает развиваться. Автор не считает свой подход единственно верным. Возьмите текущую версию за основу и с помощью [`tune-meta-project`](skills/tune-meta-project/SKILL.md) настройте порядок проверок, согласований и передачи задач под свой репозиторий.

> [!WARNING]
> **Активная разработка (Alpha) · [Предварительная версия на GitHub](https://github.com/vlv-code/meta-project/releases)**
> Фреймворк находится в стадии активной разработки и эмпирического тестирования. Спецификации, правила границ, CLI-утилиты и форматы навыков могут быстро меняться на основе практического опыта.
> 
> 💡 **Будем очень рады любой подмоге и обратной связи!** Если у вас есть желание протестировать фреймворк на своих репозиториях, сообщить о баге, предложить новый навык, улучшить скрипты или оформить Pull Request — присоединяйтесь! Подробнее см. раздел [Участие в разработке](#участие-в-разработке-contributing) и [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md).

---

## Содержание

- [Установка](#установка)
- [Архитектурные принципы](#архитектурные-принципы)
- [Структура целевого репозитория](#структура-целевого-репозитория)
- [Обследование репозитория и 8 канонических состояний](#обследование-репозитория-и-8-канонических-состояний)
- [Глоссарий](#глоссарий)
- [Компоненты репозитория Meta-Project](#компоненты-репозитория-meta-project)
- [Быстрый старт (Quickstart)](#быстрый-старт-quickstart)
- [Тестирование и валидация](#тестирование-и-валидация)
- [Документация и исследования](#документация-и-исследования)
- [Участие в разработке (Contributing)](#участие-в-разработке-contributing)
- [Поддержать проект](#поддержать-проект)
- [Лицензия](#лицензия)

---

## Установка

Установите Meta-Project как плагин или пакет для Claude Code, ZCode, Google Antigravity, Cursor, Codex, Gemini CLI или Agent Plugins: Две линии обновления: обновление плагина освежает харнесс-код (хуки, навыки, сохранённые промпты), а обновление проекта (`update-meta-project`) освежает репозиторные данные, сохраняя локальные настройки.

### Claude Code (маркетплейс плагинов)

```bash
claude plugin marketplace add vlv-code/meta-project
```

Затем внутри Claude Code: `/plugin install meta-project`

### ZCode

ZCode использует тот же пакет плагина, что и Claude Code: маркетплейс с именем `meta-project`, его источник `https://github.com/vlv-code/meta-project.git`, плагин `meta-project`. Хуки можно также подключить локально:

```bash
python hooks/install.py install --harness zcode
```

### Google Antigravity (нативный манифест плагина)

Корневой `hooks.json` репозитория — нативный манифест плагина Antigravity (`meta-project-guard`: `SessionStart`, `PreToolUse` с `--red-policy ask`, `PostToolUse`, `PreInvocation`). Хуки можно также подключить локально:

```bash
python hooks/install.py install --harness antigravity
```

На установке с привязкой `orchestrator-hosted` навык `relay-handoff` доставляет Handoff Packet через собственный CLI приложения `agentapi` (помощник `push` в `scripts/handoff_channel.py`).

### Agent Plugins (VS Code, Cursor, Copilot, Codex)

```bash
npx plugins add vlv-code/meta-project
```

Установка через Agent Plugins, Cursor (`.cursor-plugin`), Codex (`.agents/plugins`) или Gemini CLI (`gemini-extension.json`).

### skills.sh (установка отдельных навыков)

```bash
npx skills add vlv-code/meta-project
```

> [!IMPORTANT]
> Установщики отдельных навыков копируют только папки навыков. `sync-architecture` — единственный автономный навык; остальные одиннадцать требуют `scripts/` и `templates/` репозитория — устанавливайте полный плагин или пакет вместо выборочной установки отдельных навыков.

---

## Архитектурные принципы

1. **Разгрузка контекста (No Context Bloat):**  
   Корневой `AGENTS.md` содержит только базовые инварианты, принципы-ориентиры (North Stars), декларацию стека и навигационный протокол. Он всегда загружен в контекст [по документации], поэтому свободен от динамических логов и тяжелых описаний.
2. **Защита от архитектурных противоречий:**  
   В паспорте проекта фиксируются фундаментальные принципы и ориентиры решений (например: минимализм зависимостей, отказ от лишних абстракций, строгая типизация), блокирующие принятие чуждых проекту решений.
3. **Принцип неразрывной актуализации (Read + Opportunistic Refresh):**  
   Обращаясь к срезу мета-знаний перед работой, агент не просто пассивно читает его, но обязан закрывать найденные пробелы, фиксировать неточности и поддерживать целостность картины проекта.
4. **Безопасный аудит и обновление (Non-Destructive Update):**  
   Навык `init-meta-project` автоматически распознает уже существующую структуру meta-project в проекте, сохраняет все накопленные данные (`observations.md`, кастомные инварианты) и безопасно дооснащает проект новыми стандартами.
5. **Делегирование предметным навыкам стека:**  
   Вместо хардкода команд сборки и линтинга, паспорт подключает профильные навыки из оболочки агента (`python-pro`, `typescript-expert`, `docker-expert` и т.д.), несущие встроенное знание команд и стандартов.
6. **Машиночитаемые границы (Glob Boundaries):**  
   Зоны ответственности в `boundaries.md` заданы явными glob-паттернами путей, исключая субъективную интерпретацию агентом.

---

## Структура целевого репозитория

После инициализации в любом целевом проекте создается следующая стандартизированная структура:

```text
<корень_проекта>/
├── AGENTS.md                          # Паспорт-навигатор (North Stars, стек, протокол актуализации, навыки)
└── .agents/
    ├── project_knowledge/             # Срезы мета-знаний (подгружаются по требованию)
    │   ├── architecture.md            # Архитектурные основы и связи компонентов
    │   ├── boundaries.md              # Машиночитаемые зоны (зеленая, желтая, красная зоны)
    │   ├── weak_spots.md              # Известные грабли, риски и техдолг
    │   ├── observations.md            # Накопительный лог находок агентов (по категориям)
    │   └── tasks.md                   # Реестр текущих задач и чеклист координации
    ├── skills/                        # Предустановленные навыки репозитория
    │   ├── ground-meta-project/       # Восстановление контекста и диагностика дрейфа (двухрежимный)
    │   │   └── SKILL.md
    │   ├── record-observation/        # Навык атомарной записи в observations.md
    │   │   └── SKILL.md
    │   └── sync-architecture/         # Навык актуализации architecture.md
    │       └── SKILL.md
    └── team/                          # (Опционально) Команда субагентов (управляется manage-meta-project)
        ├── agent-<роль>/
        │   ├── profile.md             # Паспорт роли и телеметрия вызовов
        │   ├── notes.md               # Приватные рабочие заметки роли
        │   └── system_prompt.md       # Стартовый системный промпт роли
        └── archive/                   # Безопасно архивированные роли (через decommission-meta-project)
```

---

## Обследование репозитория и 8 канонических состояний

Meta-Project включает детерминированный движок неразрушающего обследования (`scripts/inspect_meta_project.py`), работающий исключительно на стандартной библиотеке Python 3.10+. Внутри собственного checkout фреймворка инспектор сообщает `distribution_notice` — здесь ничего не установлено; ответ для целевого репозитория — состояние `CONTEXT_UNRESOLVED` (строка ниже). Он классифицирует любой репозиторий в одно из 8 канонических состояний и оценивает матрицу готовности по 5 измерениям (`read_instructions`, `local_checks`, `skills`, `roles`, `hooks`):

| Код состояния | Каноническое состояние | Критерии и сигнатуры | Стратегия и действие |
| :--- | :--- | :--- | :--- |
| `NONE` | Обвязки нет (Greenfield) | Отсутствуют `AGENTS.md`, каталог `.agents/` и распознаваемые инструкции. | **Чистая инициализация:** Генерация полного каркаса Meta-Project под стек проекта. |
| `FOREIGN_RULES` | Чужие инструкции агентов | Обнаружены сторонние файлы (`.cursorrules`, `CLAUDE.md`, `.windsurfrules` или сторонний `AGENTS.md`). | **Сохранение и сосуществование:** Неразрушающее оборачивание без удаления чужих инструкций. |
| `HEALTHY_REGISTERED` | Meta-Project исправен (активен) | Полный комплект (`AGENTS.md`, `.agents/meta-project.json`, `boundaries.md`, скрипты); текущий харнесс активен. | **Пропуск без изменений:** Нулевой diff, отсутствие блокировок, отчёт о готовности. |
| `HEALTHY_NEW_HARNESS` | Подключение нового харнесса | Meta-Project исправен; целевой харнесс не зарегистрирован или имеет статус `planned`. | **Привязка харнесса:** Генерация привязок ролей и адаптера без затрагивания активных харнессов. |
| `CONTEXT_UNRESOLVED` | Контекст выполнения не передан | Структура Meta-Project цела, но флаги `--harness`/`--installation` не переданы: статус регистрации вызывающей стороны невозможно определить без молчаливого выбора произвольной активной установки. | **Передать контекст выполнения:** Повторный запуск с `--harness` и `--installation` зарегистрированной установки. |
| `LEGACY_UNREGISTERED` | Legacy-обвязка без реестра | Предыдущая структура Meta-Project без `.agents/meta-project.json` или движка идентичности. | **Модернизация:** Обновление заголовков таблиц, генерация реестра с сохранением истории. |
| `PARTIAL_CORRUPTED` | Частичная или повреждённая | Отсутствуют критические компоненты (нет `boundaries.md`, повреждён JSON или скрипты). | **Диагностика и восстановление:** Точечный план восстановления без перезаписи исправных срезов. |
| `INCOMPATIBLE_SCHEMA` | Несовместимая схема реестра | Реестр `.agents/meta-project.json` присутствует, но его версия несовместима с текущим тулингом. | **Только чтение:** Блокировка в режиме аудита, отказ от слепой записи до миграции схемы. |

Для запуска обследования репозитория без изменения файлов:
```bash
python scripts/inspect_meta_project.py --read-only
# -> CONTEXT_UNRESOLVED: структура цела, но контекст вызова неизвестен.
# Передайте зарегистрированные харнесс и установку для определения статуса:
python scripts/inspect_meta_project.py --harness zcode --installation zc-main --read-only
# Или в машинно-читаемом формате JSON:
python scripts/inspect_meta_project.py --harness zcode --installation zc-main --json
```

---

## Глоссарий

Термины проекта, используемые в этом README, в навыках и скриптах, — каждый термин снабжен ссылкой на канонический источник.

| Термин | Определение | Канонический источник |
| :--- | :--- | :--- |
| North Stars | Неотменяемые инварианты проекта. | [templates/AGENTS.md (§1)](templates/AGENTS.md); обоснование: [Философия и видение фреймворка (RU)](docs/framework_philosophy_and_vision.md) |
| Passport | Корневой `AGENTS.md`: инварианты плюс навигация по срезам знаний. | [templates/AGENTS.md](templates/AGENTS.md) |
| Knowledge slice | Тематический файл знаний в `.agents/project_knowledge/`, читается по мере необходимости. | [templates/project_knowledge/](templates/project_knowledge/) |
| Zones | Зеленая (автономно) / Желтая (только после обязательной проверки) / Красная (только с явным подтверждением пользователя). | [templates/project_knowledge/boundaries.md](templates/project_knowledge/boundaries.md) |
| Default Deny | Все, что не сопоставлено с зоной, считается Red. | [templates/project_knowledge/boundaries.md](templates/project_knowledge/boundaries.md) |
| Canonical state | Одно из 8 канонических состояний репозитория, определяемых при обследовании. | [Обследование репозитория и 8 канонических состояний](#обследование-репозитория-и-8-канонических-состояний) |
| Capability matrix | 5 измерений готовности: `read_instructions`, `local_checks`, `skills`, `roles`, `hooks`. | [scripts/inspect_meta_project.py](scripts/inspect_meta_project.py) |
| Opportunistic refresh | Читая срез, агент закрывает найденные пробелы без разрушительной перезаписи. | [templates/AGENTS.md](templates/AGENTS.md) |
| Facts digest | SHA-256-отпечатки срезов, чтобы не перечитывать неизмененные (`inspect --facts-digest`). | [scripts/inspect_meta_project.py](scripts/inspect_meta_project.py) |
| Decision-RTL | Шаблон обоснования архитектурного решения. | [Философия и видение фреймворка (RU)](docs/framework_philosophy_and_vision.md) |
| Astra primitives | Имена 4 существующих операций: детерминированное обследование, допуск идентичности, прием отчетов, запись наблюдений. | [docs/primitives.md](docs/primitives.md) |
| Harness | Среда агента (Claude Code, Cursor, Windsurf, ZCode, Google Antigravity и т.д.), определяемая по сигнатурам окружения. | [scripts/inspect_meta_project.py](scripts/inspect_meta_project.py) |
| Installation | Запись в `.agents/meta-project.json`, регистрирующая харнесс в этом репозитории. | [Журнал архитектурных решений и роадмап (RU)](docs/decisions_and_roadmap.md) |
| Deployment modes | Общий (коммитится в Git) / невидимый оверлей (только локально). | [Режимы развертывания (Quickstart #6)](#6-режимы-развертывания-открытый-стандарт-vs-невидимый-оверлей) |
| Режимы взаимодействия | Топология передачи задач установки `orchestrator-hosted`: `route` (каждый переход опосредуется intake dispatcher) или `chain` (роли записанного roster обмениваются Handoff Packet напрямую); объявляется в реестре (`orchestration.interaction_mode`), роль читает его из строки mode Assignment своей задачи, при отказе — `route`. | [Канонические архитектурные решения и извлечённые уроки (EN) — ADR #27](docs/decisions_and_roadmap.en.md) |

Мини-пример зон (пути иллюстративные):

```text
Green: docs/**, tests/test_*.py — автономно
Yellow: AGENTS.md, pyproject.toml — только после локальной проверки
Red: .env*, migrations/**, src/auth/** — только с явным разрешением
Всё, что не сопоставлено с зоной, — Red (Default Deny).
```

По умолчанию хуки используют интерактивный режим `ask` для изменений в Red Zone; для переопределения флагов плагина на уровне одного репозитория задайте `Red-Zone Policy: ask | force_ask | deny` в `.agents/project_knowledge/boundaries.md` (`force_ask` отключает кэш «Always Allow» в Antigravity; `deny` жёстко блокирует; ошибки и дубли откатываются в `deny`). Приоритет и CLI-флаги описаны в [hooks/README.md](hooks/README.md).

---

## Компоненты репозитория Meta-Project

- **`templates/`**:
  - `templates/AGENTS.md` — эталонный шаблон проектного паспорта с принципами-ориентирами (North Stars) и протоколом неразрывной актуализации.
  - `templates/global/AGENTS.md` — универсальный эталонный манифест для глобальной конфигурации сред агентов (First-Contact Rule, Default Deny, Circuit Breaker).
  - `templates/project_knowledge/` — заготовки файлов для каталога мета-знаний проекта (`architecture.md`, `boundaries.md`, `weak_spots.md`, `observations.md`, `tasks.md`).
  - `templates/team/` — заготовки паспорта роли (`profile.md`), изолированных приватных заметок (`notes.md`) и системного промпта (`system_prompt.md`).
- **`skills/`**:
  - `skills/init-meta-project/` — автономный навык с поддержкой двух режимов: безопасного аудита/обновления существующего `meta-project` без потери данных или первичной двухпроходной инициализации чистого репозитория с обязательным чек-листом чтения ядра (`Core Inspection Checklist`), регламентом интерактивного интервью и атомарной выгрузкой (`In-Memory Synthesis Flush`).
  - `skills/manage-meta-project/` — навык формирования, аудита и оркестровки команды специализированных субагентов проекта (.agents/team/) с адаптивной матрицей компетенций, контролем неактивных ролей (Role Pruning) и регламентами User-Mediated Handoffs.
  - `skills/decommission-meta-project/` — навык безопасной декоммиссии, изменения масштаба и архивации ролей команды агентов (.agents/team/) в `.agents/team/archive/` с финализацией телеметрии, синхронизацией корневого `AGENTS.md` и переназначением повисших задач без потери данных.
  - `skills/ground-meta-project/` — двухрежимный навык восстановления контекста и диагностики дрейфа: восстанавливает цель, состояние, идентичность и полномочия после смены сессии, переноса репозитория, обновления или компакции памяти; семантические триггеры, выборочное чтение канонических источников, идентичность через валидатор и условное продолжение вместо безусловной остановки.
  - `skills/scan-meta-project/` — навык экспресс-сканирования и глубокого аудита: проверка целостности мета-знаний репозитория, валидация 100% покрытия границ, детекция архитектурного дрейфа и устранение пробелов без повторной инициализации.
  - `skills/tune-meta-project/` — навык калибровки и оптимизации: диагностика трения Git, анализ телеметрии, адаптация топологии ролей, калибровка зон границ и кристаллизация фундаментальных инвариантов (North Stars).
  - `skills/update-meta-project/` — навык безопасного обновления фреймворка с GitHub или локального кэша с сохранением всех проектных данных в блоках `local_repo_data`.
  - `skills/record-observation/` — навык категоризированной записи наблюдений в `observations.md` с контролем дубликатов и триггерами компакции памяти.
  - `skills/sync-architecture/` — навык структурного анализа манифестов и актуализации карты компонентов.
  - `skills/triage-incident/` — навык доказательного эпистемического триажа инцидентов и тихих отказов в сплит-рантайме: машинный контроль артефактов, захват немаскированного stderr, гейт PROBE -> record-evidence -> promote, диагностический Circuit Breaker и аудит Error-Path / Fallback-Masking (см. docs/decisions_and_roadmap.md §10).
  - `skills/relay-handoff/` — ОПЦИОНАЛЬНО (сценарий `handoff_relay: enabled`): доставляет структурированный Handoff Packet в сессию другой роли — мгновенно через channel-провайдер (Claude Code), через нативные инструменты сессий на установке ZCode с привязкой `orchestrator-hosted`, или через собственный CLI приложения `agentapi` на установке Antigravity с привязкой `orchestrator-hosted` (помощник `push`), иначе при следующем старте сессии через баннер session-start хука. Под `route` запущенный чат роли звонит в дверной звонок отчёта — `SendToSession` в записанный чат диспетчера, только уведомление — а приёмный `watch` диспетчера — пояс.
  - `skills/relaunch-team/` — ОПЦИОНАЛЬНО (привязка установки `orchestrator-hosted`, сценарий `handoff_relay: enabled`): пересоздаёт чаты ролей, запущенные manage на этой установке, — архивирует их, перезапускает каждую роль от её сохранённого системного промпта на записанных моделях по умолчанию и пишет manage-отчёт с пустым списком изменений.
- **`scripts/`**:
  - `scripts/inspect_meta_project.py` — детерминированный движок обследования на Python stdlib, выполняющий классификацию репозитория по 8 каноническим состояниям, проверку матрицы готовности и учёт git worktree (поддерживает `--json`, `--read-only` и контекст выполнения `--harness`/`--installation`).
  - `scripts/check_boundaries.py` — автономный CLI гейта границ (Boundary Gate) на Python stdlib, обеспечивающий принудительный машинный контроль зон (Green/Yellow/Red) и инварианта Default Deny локально и в GitHub Actions CI (поддерживает `--audit-tree` для 100% покрытия дерева и `--install-hook` для настройки pre-commit; установленный хук пропускает санкционированное пользователем Red-Zone изменение только через явную переменную коммита `META_PROJECT_ALLOW_RED_ZONE=1`).
    Принудительная защита от самоаттестации обеспечивается в CI (trusted-base gate); локальный pre-commit хук — слой удобства, а `META_PROJECT_ALLOW_RED_ZONE=1` — локальное переопределение оператора.
    В CI гейт дополнительно принимает SHA-привязанную санкцию мейнтейнера, принесённую входящим push (`--sanction-file` + `--sanction-base-sha` + `--sanction-actor`; проверяются base-SHA, с которым сравнивается diff, и авторизованный мейнтейнер — владелец из `CODEOWNERS`).
  - `scripts/compact_memory.py` — утилита защиты контекста (Context Rot Shield), автоматически архивирующая разросшиеся таблицы наблюдений (>20 записей) и выполненные задачи в `.agents/project_knowledge/archive/`, с сохранением постоянных инвариантов `[pin]` и кроссплатформенной файловой блокировкой (`msvcrt`/`fcntl`).
  - `scripts/sync_templates.py` — утилита инъекции канонических шаблонов во встроенные скиллы, байт-копирования канонических источников в payload `resources/` пилота ленивой загрузки init и валидации 1-в-1 паритета навыков между `skills/` и `.agents/skills/` (режим `--check` для CI).
  - `scripts/record_obs.py` — автономная CLI-утилита атомарного логирования наблюдений в `observations.md` с единой категорийной шкалой из 16 категорий, синхронизированной с документацией скилла, экранированием пайпов Markdown, указанием `--actor-id` и блокировкой файлов.
  - `scripts/verify_identity.py` — валидатор многохарнессной идентичности на Python stdlib, проверяющий реестр `.agents/meta-project.json`, квалифицированные привязки `actor_id` и синхронизацию профилей ролей.
  - `scripts/manage_reports.py` — автономный движок отчётов сценариев init/manage/update/tune: канонические схемы (`templates/reports/`), детерминированные run ID, проверка свежести и допуска (`latest`/`verify` принимают `--type {init,manage,update,tune}`).
  - `scripts/update_meta_project.py` — движок управляемого обновления (SHA-пиннинг, атомарность, журнал): чтение `check`/`plan`, атомарный `apply` с журналом отката, целостностью согласованного плана и update-отчётом, офлайн-фоллбэком кеша (мёртвый origin + точный SHA + интегральный кеш), маппингом на runtime-layout, маппингом `resource`-компонентов манифеста, `--adopt-existing` усыновлением по sha-match и `restore` собственных изменений движка.
  - `scripts/triage_incident.py` — автономная CLI-утилита эпистемического триажа на Python stdlib с детерминированными подкомандами: `probe`, `record-evidence`, `promote` (fail-closed гейт против преждевременных задач на исправление), `close-probe` (закрывает проверенный probe на месте), `check-tasks` и сравнение `artifact`.
  - `scripts/record_step.py` — fail-closed CLI реестра шагов: валидированные строки шагов и Assignments диспетчера в `tasks.md` (`--open/--done/--close`, `--assignment-open/--assignment-close/--assignment-mode/--assignment-recount`); каждая запись добавляет строку телеметрии в профиль действующей роли и требует квалифицированный `--actor-id`.
  - `scripts/dist_battery.py` — приёмочная батарея дистрибутива: собирает зеркало дистрибутивного содержимого рабочего дерева в каталоге вне репозитория и запускает полную тестовую батарею внутри зеркала.
  - `scripts/handoff_channel.py` — inbox Handoff-пакетов и транспорт реле (внутренний, обслуживает `relay-handoff`): `send`/`list`/`read`/`ack`/`delivered` (`read --path-only` / `--out` для больших пакетов), приёмный `watch` (поллит один inbox и выходит на первом новом пакете — фоновый будильник диспетчера), stdio-провайдер канала Claude Code (`serve`), перевозчик Antigravity (`push` через собственный CLI приложения `agentapi`, необязательные `--title`/`--model`) с подкомандами жизненного цикла разговоров `conv-create-idle`/`conv-status`/`conv-update`/`conv-list` для intake-диспетчера на установке Antigravity с привязкой `orchestrator-hosted` (loopback-only клиент) и самопроверка `doctor`.
  - `scripts/sync_dist_branch.py` — утилита зеркалирования дистрибутива (внутренняя, стоит за `.github/workflows/sync-dist.yml`): переносит дистрибутивное содержимое ветки-источника (по умолчанию `origin/dev`) в дистрибутивную ветку текущего рабочего дерева (по умолчанию `main`); по умолчанию dry-run.
- **`hooks/`**:
  - `hooks/install.py` — автономный установщик хуков харнессов (`install`/`verify`/`uninstall` для Antigravity, Claude Code, ZCode, Cursor, Gemini CLI, Copilot, Codex и локального Git `pre-commit`).
  - `hooks/dispatch.py` — диспетчер событий без зависимостей для `pre-tool-use` (проверка зон, anti-bypass гард `Bash`/`run_command`, гард печати CSRF-токена и гард монополии agentapi — fail-closed, сопоставление по позиции команды, честная граница в `skills/relay-handoff/references/dispatcher-loop.md` — и — на установках `orchestrator-hosted` с записями запуска — красная линия сессионных инструментов по режиму взаимодействия (с исключением дверного звонка отчёта под `route` в записанный чат диспетчера) и гард записи ledger), `post-tool-use`, `post-tool-use-failure`, `pre-compact`, `pre-invocation` и `session-start` (контекст <4000 символов) с чистым stdout.
  - `hooks/hooks.json` — нативный манифест хуков плагина для Claude Code / ZCode (`SessionStart`, `PreToolUse` с `--red-policy ask`, `PostToolUseFailure`, `PreCompact`).
  - `hooks.json` — нативный корневой манифест плагина для Antigravity (`meta-project-guard`: `SessionStart`, `PreToolUse` с `--red-policy ask`, `PostToolUse`, `PreInvocation`).

Два командных гарда Antigravity (гард печати CSRF-токена и гард монополии agentapi) предотвращают небрежное раскрытие и небрежные монопольные вызовы из командной строки; они не являются песочницей — роль, имеющая shell, достаёт окружение через код (python, node, скомпилированная программа) и запускает перевозчик через косвенную подстановку переменных, файл сценария, payload `-EncodedCommand`, внедрение кода или неизвестный интерпретатор/лаунчер. Полная декларация честной границы дословно живёт в [skills/relay-handoff/references/dispatcher-loop.md](skills/relay-handoff/references/dispatcher-loop.md).
- **`docs/`**:
  - `docs/decisions_and_roadmap.md` — журнал архитектурных решений (канонический диапазон ADR #14–#23, Polyglot Monorepo Incident и Split-Runtime Silent-Failure Incident §10) и перспективный роадмап.
  - `docs/test_report_alpha_skill.md` — эмпирический отчет по итогам серии тестирований (Тесты 1–6) на тестовом бот-сервисе.
  - `docs/temporary_overrides.md` — временные калибровки правил.

---

## Быстрый старт (Quickstart)

### 1. Подготовка глобальной агентной обвязки (Universal First-Contact Setup)
Чтобы автономные агенты автоматически находили и применяли паспорта Meta-Project (`AGENTS.md`) и срезы знаний в любом репозитории, настройте окружение с помощью `templates/global/AGENTS.md`:

| Агентная среда | Путь к глобальной конфигурации | Рекомендуемое действие |
| :--- | :--- | :--- |
| **Google Antigravity / Gemini CLI** | `~/.gemini/GEMINI.md` | Дописать содержимое `templates/global/AGENTS.md` |
| **Claude Code** | `~/.claude/CLAUDE.md` | Дописать содержимое `templates/global/AGENTS.md` |
| **Cursor / Windsurf** | Global User Rules / `.cursorrules` | Вставить содержимое `templates/global/AGENTS.md` |
| **Открытые агентные раннеры** | `~/AGENTS.md` | Скопировать `templates/global/AGENTS.md` |

### 2. Подключение навыков к среде агента
Установите полный плагин или пакет для вашей среды (см. раздел [Установка](#установка)) — он несёт все двенадцать навыков (`init-meta-project`, `manage-meta-project`, `decommission-meta-project`, `ground-meta-project` и еще восемь).
Выборочная установка отдельных навыков — не путь развертывания: `sync-architecture` — единственный автономный навык, остальные одиннадцать требуют `scripts/` и `templates/` репозитория (см. примечание в разделе [Установка](#установка)).

### 3. Инициализация в проекте
Перейдите в корень любого целевого репозитория и дайте агенту команду:
```text
Подготовь репозиторий к работе с агентами с помощью навыка init-meta-project
```

Агент выполнит:
1. Анализ манифестов и файловой структуры.
2. Изучение критических компонентов (Core Inspection Checklist: БД, API, Docker, UI/валидация).
3. Создание корневого `AGENTS.md` и каталога мета-знаний `.agents/project_knowledge/`.
4. Установку локальных навыков репозитория (`record-observation`, `sync-architecture`).

### 4. Оркестровка и декоммиссия команды агентов (опционально)
Для развертывания и координации ролей специализированных субагентов:
```text
Сформируй команду агентов с помощью навыка manage-meta-project
```
Для безопасной архивации или масштабирования ролей без потери данных:
```text
Законсервируй команду агентов с помощью навыка decommission-meta-project
```

На установке с привязкой `orchestrator-hosted` каноническая команда — квад: `agent-intake-dispatcher` (intake dispatcher, декомпозиция и маршрутизация), `agent-dev-lead` (реализация), `agent-quality-guardian` (независимый аудит целостности) и `agent-github-steward` (гигиена Git и сопровождение релизов). В режиме взаимодействия `route` (по умолчанию) каждый переход между чатами ролей опосредуется intake dispatcher, и только ему разрешены сессионные инструменты; в режиме `chain` записанные участники roster обмениваются Handoff Packet напрямую (ADR #27 в [docs/decisions_and_roadmap.en.md](docs/decisions_and_roadmap.en.md)). Опциональный навык `relay-handoff` (сценарий `handoff_relay: enabled`) доставляет пакеты, а `relaunch-team` пересоздаёт записанные при запуске чаты ролей.

#### Режим Tier 0 (Micro) (<3–5k строк кода)
Для компактных проектов избыточную бюрократию снимают два сценария через `manage-meta-project`:
- **Solo (без команды):** работа напрямую с основным агентом под контролем машинных гейтов границ.
- **Tier 0 Duo:** минимальный дуэт `Developer` (разработка) ➔ `Inspector/Guardian` (аудит целостности и коммит).

### 5. Восстановление контекста и диагностика дрейфа
Если агент потерял цель, состояние, идентичность или полномочия после смены сессии, переноса репозитория, обновления или компакции памяти — либо дрейфует, циклится на спекулятивных правках или выходит за рамки роли:
```text
Восстанови контекст агента с помощью навыка ground-meta-project
```

### 6. Режимы развертывания: Открытый стандарт vs Невидимый оверлей

Meta-Project поддерживает два сценария использования:
- **Shared Repo-Level (Командный / Открытый стандарт):**  
  `AGENTS.md` и `.agents/` коммитятся в Git. Правила, карта архитектуры и реестр рисков разделяются между всеми разработчиками, агентами и CI-пайплайнами.
- **Invisible Overlay (Личный пульт для чужих/рабочих репозиториев):**  
  `AGENTS.md` и `.agents/` автоматически заносятся в локальный `.git/info/exclude` целевого проекта — они не попадают в Git. Режим экспериментальный: инициализация также правит `.gitignore` и развертывает `scripts/`, которые остаются видимыми в репозитории.

#### Опциональный бейдж-пасхалка (Easter Egg Badge)
Если вы хотите отметить, что проект спроектирован или поддерживается агентной средой, можно добавить в его `README.md` бейдж:
```markdown
[![Agent Environment: Meta-Project](https://img.shields.io/badge/Agent%20Environment-Meta--Project-5865F2)](https://github.com/vlv-code/meta-project)
```

### 7. Возобновление работы в новом чате

Чат одноразовый; память хранит репозиторий. Откройте новый чат в целевом репозитории и дайте агенту одну из двух точек входа:
- **Вручную:** если настроена команда, сначала отправьте сохранённый системный промпт роли, затем спросите `Восстанови контекст через ground-meta-project. Где мы остановились, что уже проверили и что нужно сделать дальше?` (EN: `Recover the context via ground-meta-project. Where did we stop, what have we verified and what is next?`); без ролей задавайте вопрос восстановления сразу.
- **Попросить диспетчера:** на установке `orchestrator-hosted` с включённым автоматическим режимом intake-диспетчер сам передаёт промпт роли и запрос на восстановление в записанный чат роли.

---

## Тестирование и валидация

Проект содержит автоматические тесты целостности навыков, YAML frontmatter, шаблонов и канонической структуры:

```bash
# Стандартный однопоточный прогон тестов:
python -m unittest discover -s tests -p "test_*.py" -v

# Быстрый параллельный прогон по всем доступным ядрам:
python tests/run_parallel.py

# Приёмочная батарея дистрибутива: собирает зеркало дистрибутивного содержимого
# в каталоге вне репозитория и запускает полную тестовую батарею внутри зеркала:
python scripts/dist_battery.py
```

Тесты не имеют внешних зависимостей и работают на любой системе с Python 3.10+.

---

## Документация и исследования

- [Журнал архитектурных решений и роадмап (ADR)](docs/decisions_and_roadmap.md)
- [Канонические архитектурные решения и Lessons Learned (EN)](docs/decisions_and_roadmap.en.md)
- [Философия и видение фреймворка](docs/framework_philosophy_and_vision.md)
- [Эмпирический отчет по тестированию навыков (Тесты 1–6)](docs/test_report_alpha_skill.md)
- [Эмпирический отчет по команде оркестрации](docs/test_report_orchestration_team.md)
- [Временные калибровки правил](docs/temporary_overrides.md)

---

## Участие в разработке (Contributing)

Meta-Project активно пилится, и мы открыты для любых предложений и помощи от сообщества! Будем особенно рады вкладу по направлениям:
- **Тестирование на реальных проектах:** прогон `init-meta-project` и ролевых команд на проектах с разными стеками (Rust, Go, Node.js, C/C++, мобильная разработка, микросервисы) и разбор узких мест.
- **Новые инварианты и грабли:** пополнение реестра наблюдений (`observations.md`) и калибровка шаблонов границ (`boundaries.md`) для редких краевых случаев рантайма.
- **Развитие CLI и автоматизации:** расширение zero-dependency утилит (`check_boundaries.py`, `compact_memory.py`, `sync_templates.py`) или создание адаптеров для других агентных сред.
- **Документация и переводы:** улучшение гайдов, исправление неточностей, добавление практических сценариев.

Перед созданием Pull Request ознакомьтесь с [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md).

Все изменения версий фиксируются в [CHANGELOG.md](CHANGELOG.md).

**Политика версионирования:** `1.0.0-alpha.*` — ломающие изменения допустимы в любой момент (до-контрактная фаза). `1.0.0-beta.*` — обратная совместимость внутри beta-линии является заявленной целью; ломающие изменения вносятся только при переходе на следующую минорную серию (`1.0.0-beta.N` → `1.1.0-alpha.1`, никогда как патч или пре-релизный бамп внутри `1.0.0-beta.*`), каждое — с заметкой о миграции. `>=1.0.0` — строгое семантическое версионирование (SemVer).

---

## Поддержать проект

Если Meta-Project оказался полезным, можно поддержать развитие:
- **[Boosty](https://boosty.to/oovlvoo)**
- **Криптовалюта:** USDT, сеть TON (только USDT и только эта сеть, иначе средства будут потеряны):
  ```text
  UQDASKlEmcoPuBr5-u5jSjLdXWfCiSfARjPc_wWW0qLbSreC
  ```

---

## Лицензия

Проект распространяется под лицензией [MIT](LICENSE).
