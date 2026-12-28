# Changelog

Все заметные изменения в проекте **Meta-Project** документируются в этом файле.

Формат основан на [Keep a Changelog](https://keepachangelog.com/ru/1.0.0/), и проект придерживается [Семантического версионирования](https://semver.org/lang/ru/).

**Политика версионирования:** `1.0.0-alpha.*` — ломающие изменения допустимы в любой момент (до-контрактная фаза). `1.0.0-beta.*` — обратная совместимость внутри beta-линии является заявленной целью; ломающие изменения вносятся только при переходе на следующую минорную серию (`1.0.0-beta.N` → `1.1.0-alpha.1`, никогда как патч или пре-релизный бамп внутри `1.0.0-beta.*`), каждое — с заметкой о миграции. `>=1.0.0` — строгое семантическое версионирование (SemVer).

---

## [1.0.5] - 2026-12-28

### Added / Добавлено
- **Слои без физического разделения — lane завершён (W12–W17, A60–A67)**: детекция харнесов → `adapters/harness.py` (runtime потребляет через инъекцию, W12/A60); P4/P5 vendor+harness данные → core-листья, classifier растворён в runtime (W13a/A62); mixed-ярлыки растворены, `_common` целиком → core (W13b/A62); carrier relay → `adapters/relay.py`, mixed-набор = 0 (W13c/A62); P2-1 promoted `scripts/_adapters/` в корневой пакет `adapters/` (A67); ledger-FILE механика → `scripts/_ledger_file.py` (core), движки ×3 (record_step/triage_incident/compact_memory) → runtime, shim'ы сняты — D1 complete (W15 α.1–α.3/A65); направление adapter ➔ runtime ➔ core locked, grandfather-список опустошён 1→0.
- **Объявления слоёв (Q10, A64)**: поле `area` в `templates/release_manifest.json` + declaration-lock (паритет деклараций ↔ реальность).
- **W17 Item-B (A67)**: zcode-лист `scripts/_harness_configs.py` унифицировал источник harness-конфигов; `hooks/install.py` потребляет лист через `_load_shared` (деградация к встроенной таблице); шесть gitignore-путей установщика.
- **Matrix (A64)**: re-fingerprint writer + post-apply citations hook.
- **Wave U (f) — post-write HINT (A68)**: triage-инструмент называет устаревший статус Assignment; record_step исцеляет его.
- **W8.3 (A68)**: launch-запись manage-отчёта — единственный источник roster (weak_spots:93 закрыт).
- **F4 utf-8 encoding contract (A68)**: лок `TestSubprocessEncodingContract` (динамический producer/consumer + статический AST-аудит); consumer-sweep 70 сайтов; test_integrity sweep — четыре RED-zone smoke-вызова с `encoding="utf-8"`, whitelist снят (item-1).
- **Лендинг A69+A70**: ru-en патч (локи connect init-before-manage + team-optional) + why-layer (problems-таблица владельца, hero-копия, before/after-пример, memory-механика, control-дисциплина, solo-first команда) + 7 локов `TestLandingSections` (набор лендинг-invariants → 35).

### Fixed / Исправлено
- **Hooks utf-8 output contract (A68 CI-fix)**: guarded stream reconfigure + test utf-8 decode — закрыт windows-3.12 CI red (cp1252 escapes кириллицы).
- **Wave U (d) (A68)**: семейство Workflow mode-gated вместе с session-инструментами (route-deny, chain-admit; weak_spots:21(d) закрыт).
- **R-α mirror bootstrap (A68)**: sync-dist материализует инструмент из origin/dev + ADR#23 TLB mirror guard.
- **Update-engine W15 phase-1 hardening (A64)**: TOCTOU pin, privacy echoes, closure default (Legs 2-4).
- **W16 (A66)**: manage-reports five-site echo sweep → repo-relative portable form; report_path sanitize; GONE_REMEDY pin alignment (+ --bind leg).
- **W17 Leg-A (A67)**: OBS-0185 LF writer + platform-independent byte pin.

### Changed / Изменено
- **Rule-5 family clause (A68)**: формулировка «exactly four session tools» + семейство Workflow — пины едут с прозой (mechanism sync_templates).
- **P2-2 prose sweep (A67)**: 13 мёртвых adapter-токенов across operational surfaces + dead-token invariant pin.
- **SHA-bound sanction discipline (A67/A68)**: OBS-0169 remedy — реиссусы, bound to the commit SHA (7252b90 + 2b91839).

---

## [1.0.4] - 2026-12-22

### Added / Добавлено
- **Слои без физического разделения (W11, A55–A58)**: метки `layer` у всех 69 компонентов `templates/release_manifest.json` (core 27 / runtime 31 / adapter 4 / mixed 7); направление adapter ➔ runtime ➔ core locked в `tests/test_layer_boundaries.py` через shared-резолвер `tests/_layer_graph.py` — обе формы импорта, «зубы» аудита (W11.1, A57); 14 существующих запрещённых рёбер записаны в grandfather-список как данные (staleness — RED); физический перенос отложен — слово владельца «пока».
- **Короткая CI-проверка lanes (A58)**: `.github/workflows/pr-layer-check.yml` — pre-merge check PR-into-dev по семи поверхностям слоей (реестр, манифест, два lock-модуля, резолвер, boundary- и inspection-скрипты): две lock-классов через `python -m unittest` (~10 s вместо полной батареи), zero third-party actions.
- **Relay — адресация инсталляции и дисциплина одного рабочего дерева (W8, A46/A49)**: очередь handoff адресует инсталляции, а не роли (`--to-actor` на send, `--actor` на read/ack); send-advisory one-task-in-flight; staged-tree battery + `Verified-tree`/`Verified-head` трейлеры + two-one-liner trigger как канон коммита.
- **Запуск сессий (W10, A53)**: session states, retry-дисциплина, `observed_model`, лимиты hooks.
- **Определитель ссылок с отпечатками (W7.1, A40)**: `matrix_assemble.py --check/--bind/--rebind` — схема стора 1.1.0 привязывает каждую часть цитаты к sha256 нормализованного фрагмента; FRESH-классификация всех 44 частей.
- **ID записей наблюдений (W7.2, A42)**: `[OBS-NNNN]` — номер по максимуму живого файла и архивов; `record_obs.py --backfill` (174 строки, OBS-0001..0174, под подтверждением владельца); режим ID-цитат в резолвере.
- **Якоря цитат (W7.3, A43)**: `SEC-<slug>` для разделов документов, `SYM-<dotted>` для символов кода и тестов; опциональная подсказка `@L<n>` только на якорях; живой стор мигрирован 31/44 частей.
- **Полное подтверждение ротации журнала (W6, A38)**: слово владельца покрывает всю операцию compact_memory (dry-run ➔ подтверждение ➔ apply).

### Fixed / Исправлено
- **Compactor — коллизии write-целей (A45)**: планы ротации, чьи write-цели сталкиваются, отклоняются fail-closed.
- **Hooks — первый packet не элевировает interaction mode (A47)**: дефект mode-order закрыт.
- **check-boundaries — stale hook (A39)**: `--install-hook` обновляет устаревший dispatcher-marked hook.
- **Матрица — UTF-8 на пайпах**: cp1252 runner locale больше не превращает кириллицу в UnicodeEncodeError (CI windows leg 2026-12-19); fixture git identity для custom-origin helper + registry-file mirror guard.

### Changed / Изменено
- **Промпты — точное совпадение (W9, A51)**: сохранённые промпты судятся exact-match вердиктом.
- **init-отчёт — initiated_by (A48)**: отчёт инициализации записывает вызвавшего оператора.
- **AGENTS.md meta-map (A58)**: строка CI/CD & Ownership неймет все четыре workflow (добавлен `pr-layer-check.yml`).

---

## [1.0.3] - 2026-12-19

### Added / Добавлено
- **Матрица инструкций — хранилище сборки и ассемблер (A25, W2)**: `scripts/matrix_assemble.py` — read-only ассемблер блоков инструкций диспетчера (хранилище `skills/relay-handoff/references/matrix/dispatcher-loop.blocks.json`, схема 1.0.0); фаза `conventions` с блоками DL-30 (записи ledger без открытого Assignment — отказ fail-closed и путь диспетчера), DL-31 (CHANGELOG release-scoped: исполнитель не пишет записи, дельта едет в отчёт-пакет), DL-32 (architecture-refresh обязанность в том же изменении); фазы discovery через `--help` из хранилища; sources заперты range-check-тестом (out-of-range span валит батарею).
- **Ротация журнала с триаж-безопасностью (W3)**: `scripts/compact_memory.py` — анонсирующий план в dry-run И apply (блоки к ротации с counts, retention-учёт, сохранение активных Assignments, именованные триаж-сигналы, уходящие из живого журнала, с линией, выдержкой и последствием); план-fingerprint (sha256, первые 16 hex) и гейт `apply --expect <fp>` — отказ STALE_INPUT (rc 1) при расхождении плана под локом; archive-first порядок; идемпотентное добавление чанка в архив (сходимость при прерывании, без дублей); ленивый/защищённый импорт триаж-классификатора (сбой классификации не валит advisory-поверхность SessionStart); `triage_incident.py check-tasks --include-archived` — opt-in видимость архива, никогда в advisory-пути.
- **Режимы ledger-дайджеста инспектора (A23)**: `inspect_meta_project.py --active-tasks` / `--assignment N` — переиспользуют парсеры record_step; дрейф показывается, никогда не чинится автоматически.
- **Компакт watch-уведомление (A24)**: `handoff_channel.py watch --summary-only` — метаданные-режим; дефолтные форматы байт-совместимы, замороженная подсказка не тронута.
- **Antigravity chain-режим и канон двухфазного запуска (A26)**: топология взаимодействия `chain` — roster-пиры обмениваются Handoff Packet-ами напрямую (диспетчер на intake и egress); двухфазный запуск канонизирован; директива Sanction-Authorized-Actors в boundaries; усилены Bash-гарды.

### Fixed / Исправлено
- **Три дефекта deferred-call (W1)**: (1) паритет Tier 2-гарда — обёрнутые deferred-вызовы разворачиваются в начале pre-tool-use обработчика, обёрнутые ledger/Red-Zone/anti-bypass записи судятся так же, как прямые (раньше ADMITTED); (2) case-variant маршрутизация — matcher hooks.json регистронезависим для обоих написаний (`[Dd]eferred[Tt]ool[Cc]all|[Dd]eferred_[Tt]ool_[Cc]all`), гард достижим для всех harness-написаний под anchored fullmatch; (3) install surface — `install.py` прописывает session matcher в локальные harness-конфиги (ранее локальные установки жили без Tier 2-гарда), README §3.8 документирует решение и rationale.
- **Anchored-safe session-tool matcher (A20)**: dot-star альтеррация вместо substring — Tier 2-гард достижим под anchored (fullmatch) семантикой ZCode.
- **Эхо причины отказа (A21)**: ZCode и Claude Code показывают только stderr exit-2 прогона — причина отказа Tier 2 теперь едет там (ранее отказы были невидимы: «No stderr output»).
- **Timing-контракт watch (A22)**: ограниченный sleep, дедлайн до re-poll, partial-issuance summary, immediate poll при нулевом бюджете.
- **Antigravity core (A26)**: идентичность standalone-установки, prompt sync fallback, UX движка обновления.
- **C2-зачёт триаж-классификатора (W3)**: закрытая ([x]) запись, единственный диагностический триггер которой — claim-маркер, больше не считается open-unverified — SessionStart epistemic-алерты перестают стрелять на устаревших закрытых строках (живой журнал: 2 → 0 после ротации).

### Changed / Изменено
- **Landing-страница v4**: preview владельца установлен, hero version-токен выровнен с `templates/release_manifest.json` (лок `test_landing_invariants`); статический hero — единственная правда (EN-словарь), без второй дрейфующей копии.
- **`templates/release_manifest.json`**: `compact_memory` объявляет `optional_requires: ["scripts/triage_incident.py"]` — same-family требование с lazy-гардом на стороне скрипта.

---

## [1.0.2] - 2026-12-18

### Added / Добавлено
- **Watch-примитив на принимающей стороне — `watch` в `scripts/handoff_channel.py`**: counterpart-баннер-подсказки SessionStart для роли — read-only пробуждение: выходит на первом новом пакете (или `--expect N`), печатает компактную строку и сводку `[WATCH]`, ограничен `--timeout-minutes`, переносит `--known-ids` через рестарт; правило ложного срабатывания «сначала ack, потом рестарт» задокументировано в `dispatcher-loop.md` (секция «Receiving-side watch (route mode)»).
- **Подсказка пробуждения в SessionStart**: pending-баннер («Handoff relay: N packet(s) pending») теперь несёт команду `watch` — запускать её вместо ожидания следующей партии.

### Changed / Изменено
- **Doorbell-исключение route-ветки (Tier 2-гард)**: запущенный чат роли может SendToSession/OpenSession только в записанный чат диспетчера — уведомление о готовом отчёте, пакет остаётся в inbox; резолвинг переиспользует собственный механизм launch.roles chain-ветки (без параллельного реестра), всё остальное остаётся fail-closed. Формулировка Rule 5 системного промпта исправлена соответственно; восемь сохранённых промптов ролей пересинхронизированы (`--prompts --check`: 0 дрейфа, 8 файлов несут каждое правило).
- **Запись диагностики A16 — закрыта**: entry relay-delivery в `weak_spots.md` проведён как RESOLVED-pending-commit — watch и doorbell две половины одного исправления (движок доставки пакетов).

---

## [1.0.1] - 2026-12-17

### Fixed / Исправлено
- **Пять находок внешнего ревью**: нейтрализация цитат плана и дисциплина waiver-маркеров в privacy-модуле (находка 1); сохранение псевдонимов (alias) в записях observations, ledger, триажа и update-engine (находка 2); `verify_identity` — ленивая зависимость (`lazy_requires` в манифесте), отказ до записи и JSON-отказ (находка 3); hooks (Lane R) — разбор формата команд, fail-closed дискриминатор и SessionStart-формы по документации (находка 4); витрина — релиз `v1.0.0` переведён в prerelease (обратимый флаг, тег, ассеты и заметки не тронуты), канал остаётся preview по позиции владельца (находка 5).
- **Приватность в pre-commit**: `check_privacy --staged` встроен в shipped-блок хука `check_boundaries.py` (fail-closed по WS1e; слово владельца Red-Zone, Step 443) — и тот же аудит incoming-дерева в CI-матрице (`Privacy Gate audit-tree`).
- **Канал release.yml**: prerelease для голых версий через репозиторную переменную `PRERELEASE_GATE` (слово владельца, Step 444) — читается самим tag-push раном; суффиксная логика alpha/beta/rc не тронута; публикация на тег ровно одна.

---

## [1.0.0] - 2026-12-17

### Added / Добавлено
- **Гибридный перевозчик Antigravity — `agentapi` + loopback `ConversationService` (Assignment 10)**: `push` принял необязательные `--title` и `--model` (заголовок разговора — и для `new-conversation`, и для `send-message`; модель — только для нового разговора, с `--conversation` отклоняется; та же транспортная проверка метасимволов и длины); `read` получил `--path-only` (абсолютный путь к файлу пакета для прямого `read_file`) и `--out <path>` (атомарная LF-запись) — большие пакеты читаются из файла вместо усечённого stdout `run_command`; четыре подкоманды жизненного цикла разговоров — `conv-create-idle` (пустой разговор в `RUN_STATE_IDLE` до любого промпта), `conv-status` (`runState` и аннотации через `GetConversation`), `conv-update` (заголовок, архив/разархив, pin, теги), `conv-list` (фильтры по проекту, тегам, архиву, размер страницы) — вызывают `product.v1.ConversationService` через строгого loopback-only клиента: loopback-хост (`localhost`, `127.0.0.1`, `::1`, `is_loopback`) проверяется до чтения токена, HTTP-редиректы отклоняются fail-closed, `ANTIGRAVITY_CSRF_TOKEN` читается только в памяти — для заголовка запроса, никогда не печатается и не логируется; монополия диспетчера сохранена: `--from-actor` должен быть привязан к диспетчеру, записанный не-диспетчерский чат в режиме `route` отклоняется; RED-first и adversarial-тесты на реальном локальном loopback-сервере (отказ не-loopback, отказ редиректа, отказ без токена или адреса, отказ не-диспетчера и имперсонации, молчание токена-сентинел на успехе и на HTTP 4xx/5xx и сетевых ошибках).
- **Гибридный запуск и цикл диспетчера в скиллах**: `session-launch.md` — предпочтительный однофазный гибридный запуск Antigravity (`conv-create-idle` создаёт по одному idle-разговору на роль → все UUID сначала записываются в `launch`-секцию manage-отчёта → активационный пакет доставляется `push --conversation --title`, вердикт `ACTIVATED | ...` собирается встроенным `send_message`, отчёт переводится в `activation: "verified"`); двухфазный запуск остаётся фоллбэком, когда `ConversationService` недоступен; `dispatcher-loop.md` — шаги ожидания и чтения на гибридном перевозчике (`conv-status` проверяет `runState` до пинга молчащей роли, большие пакеты читаются через `read --path-only`/`--out`, роль обязана ответить `send_message` сразу на `BLOCKED`/`ACTIVATION_FAILED`); `relaunch-team` и `decommission-meta-project` — архивирование разговоров Antigravity через `conv-update --archive` с подтверждением `conv-list --include-archived` (паритет с `SetSessionArchived` ZCode); тексты заперты обновлёнными контракт-тестами `tests/test_wave_s_contracts.py`.
- **Привязка `orchestrator-hosted` на ag-main (Antigravity)**: включена нативная оркестрация на второй живой установке (реестр: `native_orchestrator`, привязка диспетчера, режим `route`); записаны bootstrap init-отчёт и верифицированные manage-отчёты запуска (`launch`-секции); полоса F0 изолирует переменные окружения хостового Antigravity (`ANTIGRAVITY_*`) в подпроцессах приёмочных тестов.
- **`verify_identity.py --json`**: единый машиночитаемый JSON-статус идентичности на stdout.
- **Data Hygiene & Privacy — модуль и чекер (Assignment 13)**: `scripts/_privacy.py` — модуль без зависимостей: `classify`, `redact` (стабильные алиасы на вызов) и `sanitize_or_refuse` (секрет уровня BLOCK отклоняется безопасным сообщением, значение никогда не повторяется); `Finding` несёт категорию, уровень, строку, колонку и digest8 — и никакого сырого значения; категории и строгие уровни заперты (BLOCK: PRIVATE_KEY, CREDENTIAL; машинные идентификаторы, локальные пути, внутренние IP/DNS и DOMAIN\user — редактируются на записи и BLOCK у чекера; EMAIL и SESSION_ID — REVIEW у чекера, SESSION_ID понижен амандментом волны 1); контекстный allowlist никогда не даёт находок (example.com/org/net, RFC5737, RFC2606, localhost, уже редактированные плейсхолдеры). `scripts/check_privacy.py` — гейт `--staged`/`--audit-tree` (rc 0 чисто / 1 любой BLOCK), блоки вывода с File/Line/Category/Action и digest8, найденное значение никогда не повторяется; чекер не меняет файлы; бинарники пропускаются с INFO-отметкой. `templates/release_manifest.json` объявляет оба компонента.
- **Инварианты приватности в паспорте (Assignment 13, P4, санкция владельца «да» 2026-12-17)**: North Star «Privacy by Default & Portable Knowledge» (знания переносимы между машинами, операторами и харнессами; личные идентификаторы, креденшалы и машинно-специфичные пути не входят в общие знания) и инвариант «Use Is Not Publish» (право ИСПОЛЬЗОВАТЬ ≠ право ПУБЛИКОВАТЬ) — в §1 корневого `AGENTS.md` и `templates/AGENTS.md`, по строке во всех восьми сохранённых промптах ролей, в `templates/team/system_prompt.md` и в двух ресурсах скиллов с их зеркалами; опциональная CI-полоса для check_privacy в санкцию не входила — workflows остаются Red Zone, отдельное решение.
- **Маркер `PRIVACY-WAIVE` для тест-фикстур (Assignment 13, P2b)**: пять маркеров в отслеживаемых тестовых файлах, намеренно несущих синтетические секреты и идентификаторы (`test_hooks` ×2, `test_lifecycle_acceptance`, `test_inspect_meta_project`, `test_handoff_channel`), и маркеры на каждой находке шести wave-файлов — 76 waived-находок, 0 немаркированных; маркер понижает находку до INFO только её категории, паттерны не ослабляются; пост-коммитная проекция — 22 BLOCK + 44 REVIEW на дереве приёмки Assignment 13, а зачистка отслеживаемых файлов выполнена по слову владельца 2026-12-17: на релизном дереве `check_privacy` даёт rc 0, BLOCK 0, REVIEW 44.

### Changed / Изменено
- **`verify_identity.py --check --actor`**: при одновременной передаче флагов выполняется полная верификация реестра И разговора (conversation), а не только проверка актора.

### Fixed / Исправлено
- **`manage_reports.py`**: входные JSON-файлы (`--scenario-file`, `--data-file`) читаются как UTF-8 с BOM (`utf-8-sig`); ошибки чтения — fail-closed с rc=1 и структурированной диагностикой.
- **Реле: монополия диспетчера на `push`**: записанный не-диспетчерский чат в режиме `route` больше не может вызвать `handoff_channel.py push` даже с передачей `--from-actor` диспетчера; незаписанные bootstrap-чаты допускаются к `handoff_channel.py push` для первичного bootstrap, но прямые вызовы `agentapi` CLI для них остаются запрещёнными (fail closed).
- **Двухфазный запуск Antigravity**: протокол запуска разделён на фазу A (прямой `read_file` сохранённого `system_prompt.md`) и фазу B (возвратный канал `send_message`, плейсхолдер `antigravity/default`) — снята блокировка «курица-и-яйцо» и усечение stdout; документированные ограничения перевозчика (нет ListModels/WaitSessions/ReadSession) сохранены.
- **Протокол блокировки ledger (Assignment 12, дефект 02)**: единая реализация файлового лока для всех писателей общих срезов ledger — `record_obs`, `record_step`, `triage_incident`, `compact_memory` через модуль `_common.py`, приватных копий нет; окно «два писателя с двумя разными лок-файлами одного имени» закрыто; файл лока никогда не удаляется после освобождения; блокирующее acquisition ждёт освобождения и на Windows (retry-цикл, дедлайн 120 с) — конкурентные записи не теряются.
- **Движок обновления говорит правду (Assignment 12, дефекты 01, 05, 06, 07)**: `restore` резолвит установленную цель (журнал хранит resolved `target`; старый журнал резолвится runtime-отображением; неопределённая цель — явное частичное состояние, лок сохраняется); повреждённый реестр останавливает действие с актором до любой записи и называет нечитаемый реестр; `references/**` скилла ставятся вместе со скиллом под `.agents/skills/` (неотредактированный старый путь переносится, отредактированный — сохраняется и репортится; restore снимает обе раскладки); `--components` отклоняет подмножество с неудовлетворёнными same-family `requires` до любой записи, называя всех отсутствующих транзитивно, а cross-family рёбра делает видимыми — предупреждающая строка и `unmet_runtime_requires` в JSON, rc=0; `SKILL.md` и зеркало несут исправленный контракт.
- **Реле: loopback-перевозчик отказывает честно (Assignment 12, дефекты 03, 04)**: opener loopback-клиента строится с явным пустым обработчиком прокси — при заданном `HTTP_PROXY` и unset `NO_PROXY` запрос доходит до loopback-сервера (отказ редиректов сохранён); `conv-update`/`conv-status`/`conv-list` отклоняют пустой ответ (`{}`, пустое тело, пробелы) и ответ о чужом conversation id — `ok=false`, ненулевой rc, `HANDOFF_RELAY_REFUSED`, и ни одно запрошенное значение не сообщается как применённое без подтверждения самого ответа или read-back; C3-лок формулировки заперт в `tests/test_wave_u_contracts.py`.
- **Инспектор не называет потерю «healthy» (Assignment 12, дефекты 08, 11, 12)**: отсутствие любого из пяти канонических срезов — `PARTIAL_CORRUPTED` со списком `missing_components` и рекомендацией восстановить файл из Git прежде всего (`--facts-digest` сохраняет nulls; сценарий, легально не имеющий среза, не понижается); первый запуск внутри дистрибуции несёт `distribution_notice` (здесь ничего не установлено — запустите инспектор в целевом репозитории; легаси-установка без `plugin.json` не меняется); сигнатуру Codex ведут `CODEX_SESSION_ID` и `CODEX_THREAD_ID`, `CODEX_AGENT` — фоллбэк.
- **Write guard уважает `dir_fd` (Assignment 12, дефект 10)**: событие аудита с `dir_fd` резолвит относительный путь внутри этого каталога — удаление временного файла вне репозитория больше не нарушение (912 ложных ошибок Linux закрыты), запись по `dir_fd` в репозиторий — по-прежнему нарушение, событие без `dir_fd` сохраняет сегодняшнюю семантику, неразрешимый `dir_fd` считается внутренним (ложная тревога, а не слепая зона); тесты POSIX-only.
- **Каркас не прячет lock-файлы экосистемы (Assignment 12, дефект 09)**: scaffold-игнор сужен с `*.lock` до `.agents/**/*.lock` — `Cargo.lock`, `poetry.lock`, `uv.lock`, `yarn.lock` больше не игнорируются, лок-файлы фреймворка игнорируются; «append-if-absent, never overwrite» сохранён; лок `TestInitSkillGitignoreScaffold` перевёрнут на новый контракт и настоящий `git check-ignore`-тест к нему присоединён.
- **Гейты санитизации на записи (Assignment 13, P3/P3b)**: все писатели общих срезов прогоняют текст через модуль приватности до любой записи — `record_obs` (поля issue/solution/path), `record_step` (title/goal/next/summary, телеметрия и `--plan`; гейт после валидации пути и до записи), `triage_incident` (record-evidence/probe и поля promote/close-probe; метаданные артефакта хранят basename+sha256+size+mtime вместо абсолютного пути — `<LOCAL_ARTIFACT>`), `manage_reports verify` (экспортируемые поля через classify; BLOCK валит verify) и движок обновления (`approved_plan_file` → переносимая запись `{name, sha256}`; `source.repository` framework-lock — URL-подобные значения дословно, прочие как `<LOCAL_SOURCE>#`+sha256[:12], аудит потребителей проведён первым); секрет в записи отклоняется, машинный идентификатор редактируется с сохранением технической ценности (cause/steps/solution/verification и digest'ы остаются); интеграционные тесты идут на живых писателях.
- **Долг pyflakes закрыт (Assignment 13, P3b)**: пять существовавших предупреждений — в том числе typing-Union однострочник `triage_incident.py` (ехал с группой писателей) — исправлены: `python -m pyflakes scripts/ tests/` даёт rc 0 по всему дереву; lint-шаг CI whole-tree, а дерево было lint-red на 798ccaf — теперь это предпосылка релиза и часть доказательства коммита-сервиса.

### Internal / Внутреннее
- Знания и телеметрия Assignment 10: план гибридного перевозчика, живая протозапись `probe.md` (полный цикл `conv-create-idle` ➔ `agentapi send-message` ➔ `conv-update --archive` прошёл на ag-main под словом владельца), обновления срезов `architecture.md` и `weak_spots.md`, закрытие Assignment 9 и строки ledger Assignment 10, телеметрия ролей (включая Step 361).
- Знания и телеметрия: план Assignment 9, хвост zc-main (Step 348) и строки Steps 349–355, обновления срезов архитектуры/наблюдений/weak_spots и закрытие телеметрии ролей.

### Documentation / Документация
- **Финальная документация к первому стабильному релизу**: README (EN/RU, зеркальные близнецы) — пути установки для всех семи харнесов (включая ZCode и Antigravity), недостающие скрипты и их реальные флаги, хуки и их честная граница, agent-team-параграф quickstart, глоссарий, гибридный перевозчик в описаниях компонентов; CONTRIBUTING (EN/RU) — дерево репозитория по фактическому состоянию, канонические заголовки скиллов, параллельный раннер; лендинг `docs/index.html` — метатеги, быстрый старт, секции команды и хуков с честной границей, исправленные счётчики и зоны, блок «Новое в 1.0.0» (заперт новым тестом `tests/test_landing_invariants.py`); паспорт `AGENTS.md` и шаблон — актуальная карта репозитория (12 скиллов, 13 публичных скриптов, слой хуков), реестр скиллов и команды `handoff_channel` в §5; справочный слой — `hooks/README.md` (гарды Antigravity: токен-гард, гард монополии agentapi, содержимое SessionStart), `scan-meta-project`, схема `templates/reports/manage_report.json` (RED→GREEN), реестр провайдеров и фронтматтер `relay-handoff`; манифесты дистрибуции (описания маркетплейсов); исторические записи под `docs/` помечены как снапшоты, мёртвые ссылки починены; `docs/release_notes_v1.0.0.md` — история первого стабильного релиза.

### Planned / В планах
- Интеграция обратной связи сообщества и эмпирические тесты на многоязычных репозиториях.
- Разработка шаблонов адаптеров для альтернативных агентных сред.

---

## [1.0.0-beta.8] - 2026-12-16

### Added / Добавлено
- **Antigravity native carrier — provider seam and `push` (Assignment 8, lane N1)**: провайдер `antigravity-agentapi` встал в `SENDER_DELIVERY_PROVIDERS`, предикаты — как данные (`PROVIDER_PRECONDITIONS`: привязка `orchestrator-hosted` + харнесс `antigravity` установки); команда `push` — дверной звонок: строка-указатель и тема (`--full-body` — opt-in, ограничен), `--conversation` нацелен на записанный разговор (`send-message` продолжает его), без него — `new-conversation`; вызов с границей (`--timeout-seconds`, по умолчанию 60); fail-closed конверт (нет CLI, нет окружения — только присутствие `ANTIGRAVITY_LS_ADDRESS`, значение никогда не читается — ненулевой выход, неразбираемый ответ, таймаут); отказ транспорта свыше 8000 символов или на `& | < > ^ % ! " ( )` либо CR/LF называет нарушающие символы и никогда не обрезает молча; marking доставки остаётся отдельным `delivered --via antigravity-agentapi` (порядок at-least-once).
- **Привязка и идентичность разговоров Antigravity (полоса N2)**: launch-секция manage-отчёта записывает разговоры Antigravity в поле `session_id` (`LAUNCH_ID_PATTERNS`: antigravity → UUID, прочие харнессы → `sess_`/`session_`); `resolve_conversation_identity` резолвит conversation id в единственные role/installation/actor и отклоняет unrecorded, ambiguous, не-antigravity или binding-less id; antigravity hosted-привязка валидируется существующим правилом `native_orchestrator`.
- **Идентичность, тексты и гарды (полоса N3)**: `verify_identity --check` резолвит `ANTIGRAVITY_CONVERSATION_ID`, когда реестр называет antigravity-установку (иначе байт-в-байт как прежде; `IDENTITY_UNRESOLVED` — fail-closed); SessionStart инжектирует identity-блок или явный UNRESOLVED-блок; правило 5 промпта называет обоих перевозчиков, 8 сохранённых промптов пересинхронизированы (0 drift); гарды в `hooks/dispatch.py` — токен-гард (Default Deny на `ANTIGRAVITY_CSRF_TOKEN` с любым синтаксисом доступа, каждый разговор, диспетчер включительно; presence-тесты разрешены) и гард монополии agentapi (`new-conversation`/`send-message` отклонены в разговоре роли под route, записанный диспетчер допущен, unrecorded или отсутствующий conversation id — fail-closed в роль), сопоставление по позиции команды. Round 7 closes the last declared open guard lines: backtick command substitution (at the top level and inside double-quoted segments), `<(`/`>(` process substitution, the `coproc` keyword, the spaced cmd comparison inside `if [not]`, and flag-with-separated-value consumption in the monopoly scan all deny now; the known-open list beyond the honest boundary is empty. A flag with a separated value consumes that value only when it is a plain word — never a dash token nor a monopoly subcommand. An internal error of either guard denies with a reason; the hook never passes a line because a guard crashed. Честная граница гардов дословно из `skills/relay-handoff/references/dispatcher-loop.md`:
  - The honest boundary: these guards prevent casual disclosure and casual monopoly calls from a command line; they are not a sandbox — a role with a shell reaches the environment through code (python, node, a compiled program) and runs the carrier through variable indirection, a script file, an `-EncodedCommand` payload, code embedding or an unknown interpreter or launcher. Known open, declared: after round 7 no guard line is known open beyond the list above — the backtick, process-substitution, `coproc`, spaced-comparison and flag-with-separated-value families deny now. The two facts the command line cannot settle stay with the live validation (N4) to record, not as open guard lines: which shell the Antigravity terminal runs `run_command` with, and whether the agentapi CLI's parser accepts a flag before the subcommand (the guard matches both orders and is written shell-agnostic on purpose). The red line text, the fail-closed defaults and the live validation bound the realistic surface; obfuscation-resistance is not claimed, and this declaration is the boundary.

---

## [1.0.0-beta.7] - 2026-12-14

### Added / Добавлено
- **Хвост волны S — сохранённые промпты несут все правила шаблона (Steps 175–176)**: все восемь сохранённых промптов ролей в `.agents/team/*/system_prompt.md` несут каждое правило `templates/team/system_prompt.md` (drift-lock контракт RED → механическая синхронизация → GREEN): запущенный чат роли получает красную линию сессионных инструментов; это был prerequisite E2 opt-in zc-main, постоянная пересинхронизация живёт в механизме полосы U3.
- **Волна U — топологии взаимодействия `route`/`chain` (lanes U1–U4, U6; Steps 177, 179, 182, 185; ADR #27)**:
  - Режим взаимодействия объявляется в единственном источнике — `installations.<id>.orchestration.interaction_mode` в реестре (валидатор блока, fail-closed резолвер; нигде не объявлен = `route`, существующие проекты не затронуты); init-скилл задаёт вопрос о режиме только при привязке `orchestrator-hosted`, с обязательным раскрытием стоимости, и записывает ответ в `recommendations_for_manage.interaction_mode`; manage фиксирует режим и сверяет launch echo с реестром (фоллбэк — `route`).
  - Механизм пересинхронизации сохранённых промптов в `scripts/sync_templates.py` под явным флагом `--prompts`: правила шаблона вставляются в сохранённые промпты с подстановкой плейсхолдеров, сохранённые строки не регенерируются.
  - Референс chain-протокола и dispatcher-loop для обоих режимов (лестница восстановления, правила доверия, egress-протокол: сверка с планом, маршрутизация rework, контракт escalation); аддитивные поля Handoff Packet в `scripts/handoff_channel.py` (`roster`, `attempt`, `mode`; kinds `escalation` и `rework`) с fail-closed валидацией; mode-строка `doctor` со сверкой реестра и launch record.
- **Репродуктивная приёмка дистрибутива (Step 189)**: `scripts/dist_battery.py` (DIST_ONLY, вне манифеста компонентов — как `sync_dist_branch.py`) собирает приёмочную копию рабочего дерева и запускает на ней полную батарею: одно и то же дерево для каждой роли; предикат установки — файл реестра (в git нет пустых каталогов); `tests/_dogfood.py` несёт общий предикат; `AGENTS.md` §2 дополнен токеном.
- **Ledger stage 2 — Assignments (Step 192)**: ledger хранит Assignments по модели владельца: маркер внутри строки и задачи в column-0, глаголы инструментов `--assignment-open` / `--assignment-close <N>` в `scripts/record_step.py` (новая строка шага встаёт под новейший открытый Assignment), retention в `scripts/compact_memory.py` — по Assignment (разрез компакции не рвёт блок); тексты AGENTS.md, шаблонов и resource-копий обновлены; `tests/test_ledger_assignments.py` (830 строк) и `test_compact_memory.py` (+305) запирают движок и retention.
- **Wave U lane U5 Tier 1 (Step 194)**: правило 5 промпта роли стало mode-qualified — сессиные инструменты к произвольным чатам только у intake dispatcher (чаты ролей по-прежнему запрещены той же строкой); правило 15 читает interaction mode из строки Assignment (владелец, 2026-12-10), а не из пакета пира или переключателя установки; обе строки — по одной на оба режима, без перегенерации при смене режима; 8 stored-промптов пересинхронизированы механизмом U3 (по 2 строки на файл); контракты в `tests/test_wave_u_contracts.py`, `test_wave_u_prompt_sync.py` (pre-U5 строки для line-for-line сравнения).
- **Вторая юнит ledger — строка mode, recount и безопасная нумерация (Steps 205, 211)**: команда `--assignment-mode <N>` (только intake dispatcher) заменяет строку `mode:` открытого Assignment на месте — тот же режим отклоняется, а summary с меткой `Step N:` или `Assignment N:` отклоняется (close-команды читают такую метку как двойное закрытие); каждое письмо `scripts/record_step.py` пересчитывает строку `status:` всех Assignments живого ledger, плюс команда on-demand `--assignment-recount` (`--dry-run` выходит с кодом 2, пока строка устарела, — готовый гейт commit-сервиса); следующий номер шага считает только строки шагов — упоминания числа в чужом тексте больше не съедают номер; пересинхронизация промптов заменяет сохранённую строку текущим рендером шаблона, когда она слово в слово равна рендеру отозванной строки (раньше механизм держал отозванные и правленные от руки строки в промпте навсегда).
- **Assignment-aware скиллы и тексты (задачи T4 и T6b; Steps 200, 214)**: скиллы `ground-meta-project`, `scan-meta-project`, `decommission-meta-project` и оба relay-референса (`chain-protocol.md`, `dispatcher-loop.md`) читают механизм Assignments и источник режима задачи: режим — строка `mode:` строки Assignment, её пишет intake dispatcher, и роль читает её на каждом grounding (роль в полёте при смене строки читает текущую строку, а не ту, что читала раньше); паспорта (AGENTS.md §5 — корень, шаблон, init-ресурс и зеркало) и правило 7 ledger называют команды `--assignment-mode` и `--assignment-recount`; оба референса повторяют предложения правила 15 слово в слово, и тест читает их бок о бок — позднее перефразирование правила заставляет референсы следовать за ним.
- **Mode-aware guard Tier 2 — волна U полоса U5 Tier 2 (задачи T7 и T7b; Steps 219–221, 227)**: pre-tool-use гард в `hooks/dispatch.py` для записанных чатов ролей установок `orchestrator-hosted` — красная линия сессионных инструментов становится машиночитаемой: гард определяет управляемый чат по launch record, читает активный режим из строки `mode:` открытого Assignment вызывающей роли (фоллбэк: первый handoff-пакет, затем установка), в `route` отклоняет все сессионные инструменты, в `chain` допускает ровно четыре (отправка и открытие чата участнику roster, ожидание только своих отправок, read-only чтение); ненайденная или нестандартная строка mode и нечитаемый ledger откатываются в `route`, нечитаемые реестр или launch record дают fail-closed, неизвестная форма сессионного инструмента отклоняется в обоих режимах; вторая строка (T7b) — ручная запись в `tasks.md` из управляемого чата отклоняется (ledger пишет только `scripts/record_step.py`, гард парсит его собственными функциями); построен на facts, записанных из пробы DIAG-2 (Step 219); первая живая установка — zc-main этого репозитория (E2 opt-in, Steps 252–253).
- **Полировка движка II — триаж, аудит по форме, одни часы (Step 230)**: `scripts/triage_incident.py` получил глагол `close-probe` — закрывает проверенную пробу на месте (шапка строки и штамп автора остаются), требует якорь доказательства (`--artifact` или `--sha256`, равный digest'у evidence строки), иначе EVIDENCE_MISMATCH; одна формальная классификация открытых непроверенных пунктов для `check-tasks`, SessionStart-баннера и pre-compact advisory — открыт пункт со строкой PROBE или FIX, где после последней гипотезы нет `evidence:`, а не любой текст, упоминающий диагностический id; ledger-инструменты (`record_step.py`, `triage_incident.py`) штампуют одним локальным часам через хелпер `scripts/_common.py` — ранее записанные строки своих штампов не меняют.
- **Волна U задача T10 — документная полоса U7 (Step 234; ADR #27)**: ADR #27 «Interaction Topologies: `route` and `chain`» в каноническом английском документе решений; документация guard'ов по факту сборки (план волны U §3.7 — источник режима, precondition 1 `chain-protocol.md`, пункт 8 `hooks/README.md` — порядок чтения режима и запрет ручной записи ledger); манифест: `requires` для `hooks/dispatch.py` объявляет четырёх общих помощников, которые гард грузит через `_load_shared` (`verify_identity`, `handoff_channel`, `_report_intake`, `record_step`).
- **T13 — разовая компакция памяти (Steps 241–243)**: dry-run отчёт, затем фаза apply по слову владельца, без флагов, двумя файлами за один прогон: собственный ledger репозитория фреймворка ротирован по юнитам Assignments — 74 строки наблюдений переехали в месячный архив `observations_202612.md`, закрытые легаси-строки схлопнуты в `tasks_archive.md`; строки in-flight (`[>]`/`[?]`) и `[pin]` сохранены.
- **Полоса backfill — живой заголовок ledger по шаблону (Steps 247–248)**: заголовок `tasks.md` приведён к шаблону слово в слово (правила 1–7, включая правило Assignments и триажное правило); два временных лока, пинивших временное состояние заголовка, перенесены вместе с изменением и стали сильнее (verbatim-сравнение с правилом шаблона вместо clause-strip); ретроспективная запись приёмки архивированного Step 165 на слове владельца (хвост E1); evidence-указатель DIAG-2 — closure пробы читается по строке архива с sha256, а его четыре строки наблюдений после компакции T13 разложены по двум архивам.
- **E4 — North Star TDD-First (Step 251; ADR #28)**: подтверждённый владельцем bullet в секции 1 четырёх копий `AGENTS.md` (корень, шаблон, init-ресурс и его зеркало — зеркала пишет только `scripts/sync_templates.py`): имплементационная работа начинается с падающего теста — контракт RED до кода имплементации, состязательные (adversarial) кейсы в той же фазе, GREEN достигается только когда тест проходит; документная и records работа освобождена там, где нет тестируемого контракта; Adversarial Testing Invariant стоит сразу за новым bullet'ом без изменений; bullet заперт пословно в `tests/test_wave_u_contracts.py` (RED на до-правковых копиях и на экспорте 2729c6a, 10 из 10 мутантов killed в scratch); Decision-RTL из пяти полей записан в строку полосы; ADR #28 с уроком TDD в каноническом английском документе решений следует в полосе C3 этого же релиза.
### Fixed / Исправлено
- **Компакция ledger перемещает блоки целиком (Step 188)**: закрытая строка больше не уходила в архив без своих checkpoint-строк — единица ротации и архивации теперь блок (строка + вложенные строки goal/decided/done/open/next); пороги 10/5 и guard-блоки `[>]`/`[?]` не изменились.

---

## [1.0.0-beta.6] - 2026-12-08

### Added / Добавлено
- **Волна S — завершение (S7, D11) (Steps 159–163)**:
  - ADR #26 «Native Session Orchestration» в каноническом английском документе решений (с замком `required_adrs` в `tests/test_docs_invariants.py`); строки контекста перезапуска в `ground-meta-project` и `decommission-meta-project` (+ зеркала и resource-копия init).
  - D11: `.agents/handoffs/**` смаплен Green в живой, шаблонной и обеих resource-копиях `boundaries.md`, папка добавлена в `.gitignore`; `tests/test_wave_s_d11.py` запирает маппинг, look-alike-соседей и паритет копий.
### Fixed / Исправлено
- **Intake первого развёртывания (Steps 164–165)**: `manage` Phase 6 предписывал повторный `init` после правки ростера так, что исполнительный отчёт мог заякориться за устаревшим init-отчётом — теперь отчёт создаётся против актуального init-отчёта, любое существенное изменение входа кроме реестра обновляет его сперва; `scenarios.md` дополнен канон-листом ignore-блока; `tests/test_first_deployment_intake.py` запирает порядок развёртывания.

---

## [1.0.0-beta.5] - 2026-12-07

### Added / Добавлено
- **Волна S — нативная оркестрация сессий (Steps 144–146, 149–157)**:
  - Движок отчётов: `scripts/_report_models.py`, `scripts/manage_reports.py` и init/manage отчёты несут model defaults и session-launch данные; добавлен fail-closed ключ сценария `handoff_relay` (`enabled` / `disabled`; отсутствует = не объявлен = выключен).
  - `skills/manage-meta-project/references/session-launch.md` — один алгоритм запуска с тремя вызывающими (runtime binding диспетчера, запуск из навыка, machine flow manage); `skills/init-meta-project`, шаблоны и `templates/release_manifest.json` обновлены (новые компоненты и reference-ресурс).
  - Реле: провайдер `zcode-session` (отправитель сам доставляет пакет в чат роли и помечает delivered; порядок at-least-once send → push → mark; помечает доставку только отправитель пакета), референс `dispatcher-loop.md` и опциональный навык `relaunch-team` (только при привязке `orchestrator_hosted`).
  - В репозитории фреймворка реле включено (решение D10): `scenario.handoff_relay = enabled`; путь `.agents/handoffs/**` остаётся Red по Default Deny до задачи D11.

---

## [1.0.0-beta.4] - 2026-12-03

### Added / Добавлено
- **Интерактивная политика Red-Zone (`ask` по умолчанию, `force_ask`, директива `boundaries.md`) (Steps 140–142)**:
  - В `scripts/check_boundaries.py` добавлен fail-closed парсер `parse_red_zone_policy` для директивы `Red-Zone Policy:` в `boundaries.md` с приоритетом `boundaries.md > CLI --red-policy > default ask` и игнорированием заголовочных строк.
  - В `hooks/dispatch.py`, `hooks/install.py`, `hooks.json` и `hooks/hooks.json` политика `--red-policy` по умолчанию переключена на `ask`; добавлен режим `force_ask` (с проверкой поддержки в Antigravity) и поддержка переопределения через `boundaries.md`.
  - Канонический шаблон `templates/project_knowledge/boundaries.md` и копии `init-meta-project/resources/boundaries.md` дополнены значениями по умолчанию для `Red-Zone Policy`, а `skills/init-meta-project` (`SKILL.md`, `references/scenarios.md`), `hooks/README.md`, `README.md` и `README.ru.md` обновлены калибровкой Q2 и приоритетом политик.

---

## [1.0.0-beta.3] - 2026-12-02

### Added / Добавлено
- **Поддержка Antigravity в тонком слое хуков (Steps 134–138)**:
  - Добавлен харнесс `--harness antigravity` в `hooks/dispatch.py` и `hooks/install.py` (`.agents/hooks.json`), корневой манифест плагина `hooks.json` и синхронизация через `scripts/sync_dist_branch.py`.
  - Добавлена детекция установленных хуков Antigravity в `scripts/_inspect_classifier.py` и документация всех 7 харнессов в `README.md` и `README.ru.md`.
- **Волна R — опциональный навык `relay-handoff` (Steps 132–133)**:
  - Добавлены `scripts/handoff_channel.py` (`send`/`list`/`read`/`ack`/`serve`/`doctor`), навык `skills/relay-handoff/` (провайдер каналов Claude + inbox-фоллбэк) и fail-closed гейт сценария `handoff_relay`.
- **Волна автоматизации 1 (Steps 130–131)**:
  - Добавлен CLI `scripts/record_step.py` для валидированной записи шагов в `tasks.md` и телеметрии в `profile.md`, единый источник таблиц валидации в `scripts/_common.py`, защита тестов от мутаций рабочего дерева (`tests/_write_guard.py`) и запуск `CI` на ветке `dev`.
- **Политика транзиентных субагентов (Steps 127–129)**:
  - Добавлен опциональный параметр сценария `scenario.subagents` (`enabled` / `disabled`): транзиентные субагенты ограничены ролью приватных ассистентов, а межролевые передачи выполняются исключительно через Handoff Packet.

### Fixed / Исправлено
- Исправлено определение хоста харнесса в режиме плагина (`_load_shared`) в `hooks/dispatch.py` (Wave R).
- Обеспечена запись с окончаниями строк `LF` в `scripts/compact_memory.py` и распознавание таймстампов `YYYY-MM-DD HH:MM` в `scripts/triage_incident.py check-tasks`.
- Восстановлен регрессионный замок маркеров закрытия ADR #23 (`TestAdr23ClosureMarkers`) в `tests/test_docs_invariants.py`.

---

## [1.0.0-beta.2] - 2026-11-26

### Added / Добавлено
- **Волна Z3.2 — Защита от обхода границ через Bash, подсказка Circuit-Breaker и хук PreCompact (§11.3)**:
  - Добавлен барьер `pre-tool-use` для инструмента `Bash` в `hooks/dispatch.py`, блокирующий обход проверок (`git commit --no-verify`, деструктивные `rm -rf`, `chmod`), с сохранением допуска для безопасных команд (`git status`, `ls`).
  - Реализован эвристический механизм `post-tool-use-failure`, фиксирующий серии сбоев инструментов в скользящем окне и выдающий явную подсказку Circuit-Breaker о необходимости остановки и аудита ошибок.
  - Добавлен хук жизненного цикла контекста `pre-compact`, уведомляющий агента о предстоящей компактификации памяти через `compact_memory.py`.
  - Добавлена 5-я контрольная сухая проба в `hooks/install.py verify` для верификации барьера `Bash`.

### Fixed / Исправлено
- **Волна Z3.2 — Интеграция реальных движков в SessionStart и экранирование путей плагина**:
  - Подключены реальные скрипты диагностики и инспекции (`scripts/inspect_meta_project.py`, `scripts/compact_memory.py`, `scripts/triage_incident.py`) в обработчике `session-start` вместо синтетических заглушек.
  - Путь `${CLAUDE_PLUGIN_ROOT}` в `hooks/hooks.json` заключён в кавычки (`\"${CLAUDE_PLUGIN_ROOT}\"`) для безопасного исполнения в путях с пробелами.
  - Добавлено обязательное поле `homepage` в манифест плагина Claude (`.claude-plugin/marketplace.json`).

---

## [1.0.0-beta.1] - 2026-11-25

### Added / Добавлено
- **Волна Z4 — Финализация бэклога: Tier 0 Micro mode, канонический английский ADR-срез и протокол Decision-RTL (Backlog Closure, §7.3)**:
  - Документирован режим Tier 0 (Micro) в `README.md` и `README.ru.md` (Solo и Duo) для компактных проектов (<3–5k LOC).
  - Создан канонический английский документ решений `docs/decisions_and_roadmap.en.md` (ADR #14–#23, #25 и Lessons Learned) без плейсхолдеров.
  - Протокол Decision-RTL (P2.4, ADR #16) внедрён в канонический шаблон `templates/AGENTS.md`, корневой `AGENTS.md`, `skills/init-meta-project/resources/AGENTS.md` и `skills/sync-architecture/SKILL.md`.
- **Волна Z3 — Тонкая экосистема адаптеров хуков харнессов и гигиена артефактов (Harness Hooks Ecosystem, §11.3)**:
  - Добавлены модули `hooks/dispatch.py` (чистый stdout-диспетчер событий с маршрутизацией без Context Bloat для Claude Code, Cursor, Gemini CLI, Copilot, Codex, ZCode) и `hooks/install.py` (установка, верификация сухими пробами и удаление хуков харнессов и локального git pre-commit).
  - Добавлен нативный манифест хуков плагина `hooks/hooks.json` для Claude Code / ZCode.
  - Детекция установленных хуков харнессов в `scripts/_inspect_classifier.py` (`capabilities.hooks` 2B) и интеграция `hooks/**` в `templates/release_manifest.json` и `scripts/sync_dist_branch.py`.

### Fixed / Исправлено
- **Волна Z3.1 — Сквозной доступ на чтение по ADR #15 и вложенные схемы хуков (Hook Schemas & Read Pass-Through)**:
  - Реализован сквозной допуск (pass-through allow) для инструментов чтения (`Read`, `read_file`, `grep`, `glob`, `list_dir`) в `hooks/dispatch.py`, исключающий взаимоблокировку (deadlock) при доступе к файлам Red Zone (`boundaries.md`, `weak_spots.md`) в режиме `--with-read-gate`.
  - Выравнивание схем генерации конфигов хуков в `hooks/install.py` и `hooks/hooks.json` под официальные спецификации харнессов: вложенная структура `hooks: [{type: "command", command: ...}]` для Claude Code, Codex, Gemini CLI и Copilot, `version: 1` для Cursor.
  - Сохранение соседних пользовательских хуков внутри общих матчеров (`Edit|Write|MultiEdit`) при установке и удалении.
  - Добавлена 4-я контрольная сухая проба в `hooks/install.py verify` для верификации инварианта ADR #15 и информационное предупреждение для ZCode.
- **Волна Z3 — Разделение постоянных и транзиторных артефактов обновления (Update Hygiene, §11.3)**:
  - Изоляция транзиторных файлов `.agents/update.lock`, `.agents/update.journal.json` и временных бэкапов в `.gitignore` при сохранении постоянных аудируемых отчётов `.agents/reports/*/update/*.json`.
  - Выравнивание процедурных закрытий в `skills/init-meta-project/SKILL.md` и `skills/update-meta-project/SKILL.md`.

---

## [1.0.0-alpha.9] - 2026-11-25

### Added / Добавлено
- **Волна Z2 — Нативные маркетплейс-манифесты и фильтрация дистрибуции (Vendor Packaging, §11.2)**:
  - Добавлены нативные манифесты для Codex CLI (`.agents/plugins/marketplace.json`), Cursor (`.cursor-plugin/plugin.json`, `.cursor-plugin/marketplace.json`) и Gemini CLI (`gemini-extension.json`) с единым версионированием из `templates/release_manifest.json`.
  - Реализована строгая fail-closed фильтрация в `scripts/sync_dist_branch.py`, допускающая перенос `.agents/plugins/**` в дистрибутивную ветку `main` с полной изоляцией dogfooding-файлов (`.agents/team/**`, `.agents/project_knowledge/**`, `.agents/reports/**`).
  - Резервирование каталога адаптеров хуков `hooks/**` в `boundaries.md` для Wave Z3.
- **Волна Z2 — Progressive Disclosure процедурных навыков (Scalability & Token Optimization, §11.2)**:
  - Вынесение объёмных каталогов сценариев, матриц компетенций и справочников устранения неполадок в лениво подгружаемые файлы `references/` (`skills/init-meta-project/references/scenarios.md`, `skills/manage-meta-project/references/competencies.md`, `skills/update-meta-project/references/troubleshooting.md`).
  - Сохранение лимита контекста ключевого навыка `manage-meta-project/SKILL.md` (230 строк при ограничении <= 240) с контрактом `MISSING_RESOURCE`.
  - Регистрация компонентов `references/` в `templates/release_manifest.json` и их автоматическое зеркалирование в `scripts/sync_templates.py` (включая флаг `--global-skills`).
- **Волна T — Доменная консолидация тестов и параллельный тестовый раннер (Test Optimization & Modernization, §11.0)**:
  - Высокопроизводительный параллельный тестовый раннер `tests/run_parallel.py` на базе Python stdlib (`concurrent.futures.ProcessPoolExecutor`) с планировщиком LPT (Longest Processing Time first) и ускорением прогона батареи более чем в 7 раз (с ~12–13 мин до ~55–60 с).
  - Консолидация разрозненных исторических волновых файлов (`test_*wave_*.py`) в стабильные доменные модули (`test_manifests_and_packaging.py`, `test_update_engine.py`, `test_update_engine_security.py`, `test_skills_and_templates_contracts.py`, `test_sync_and_resources.py`, `test_triage_incident.py`, `test_lifecycle_acceptance.py`, `test_common_and_envelopes.py`, `test_docs_invariants.py`).
  - Оптимизация тестовых фикстур git через шаблонное клонирование (`tests/_git_fixtures.py`), устранившая узкие места ввода-вывода при генерации тестовых репозиториев на Windows.
- **Волна K — Эпистемический триаж и дисциплина доказательств (Split-Runtime Silent-Failure Remediation, §10)**:
  - Процедурный навык `skills/triage-incident/SKILL.md` и детерминированная CLI-утилита `scripts/triage_incident.py` на Python stdlib (`probe`, `record-evidence`, `promote`, `check-tasks`, `artifact`).
  - Двухфазная структура `tasks.md` с разделением диагностических проб (`- [?] PROBE`), обязательного поля доказательства (`evidence:`) и задач на исправление (`- [ ] FIX`).
  - Эпистемические инварианты `Evidence-First Triage`, расширенный `Circuit Breaker` (опровергнутые гипотезы + аудит `Error-Path / Fallback-Masking`), `Toolchain Handoff Tripwire` и переносимая анти-угодливость в `templates/AGENTS.md`, `templates/team/system_prompt.md`, `skills/manage-meta-project` и `skills/ground-meta-project`.

### Fixed / Исправлено
- **Волна Z2 — Hardening ротации задач и декомпозиция монолитов (Memory Compaction & Monolith Decomposition, §11.2)**:
  - Идемпотентная вставка блока `> [!NOTE]` об архивации задач в `scripts/compact_memory.py` с автоматическим схлопыванием дубликатов.
  - Гарантированное best-effort удаление `.lock`-файла после освобождения файловой блокировки в `compact_memory.py` (выравнивание с `record_obs.py` и `triage_incident.py`).
  - Защита активных чекпоинтов `- [>]` и диагностических блоков `- [?] PROBE` от случайной архивации при ротации `tasks.md`.
  - Декомпозиция крупноблочных монолитов ядра (ADR #22): разделение `scripts/inspect_meta_project.py`, `scripts/manage_reports.py` и `scripts/update_meta_project.py` на компактные модули (`_inspect_classifier.py`, `_report_models.py`, `_report_intake.py`, `_update_bundle.py`, `_update_merge.py`) с сохранением 100% обратной совместимости CLI и публичных импортов.
- **Волна Z1 — Устранение дефектов ядра, резолв плагинов и гигиена срезов (Core P1 Defects & Slice Hygiene, §11.1)**:
  - Нормализация форматов `input_fingerprints` (поддержка `list` и `dict`) в проверке устаревания отчётов `scripts/manage_reports.py` и синхронизация схемы `templates/reports/update_report.json`.
  - Зеркалирование ресурсов навыков (`resources/`) при глобальной синхронизации `scripts/sync_templates.py --global-skills`.
  - Динамический резолв корневого каталога скриптов `__root` в навыках (`skills/*/SKILL.md`) для поддержки сред с нативными кэшами плагинов (Claude Code, Cursor, Codex).
  - Автоопределение единственной активной инсталляции при запуске `scripts/inspect_meta_project.py --harness auto` (устранение ложного отказа при однозначной топологии).
  - Актуализация срезов знаний `architecture.md` и `weak_spots.md`, выравнивание флагов запуска утилит в `AGENTS.md` (§5).
- **Волна K.1 — Усиление шлюзов эпистемического триажа и зависимостей манифеста**:
  - Строгая валидация доказательств в шлюзе `triage_incident.py promote` (отклонение trailing-гипотез без верифицированного `evidence:`).
  - Явное декларирование зависимости `scripts/triage_incident.py` для навыка `ground-meta-project` в `templates/release_manifest.json` и детерминированный fallback-путь.
  - Синхронизация системных промптов и профилей 7 активных ролей команды (`.agents/team/`) с инвариантами Wave K (Правила 1–13, §4.8).

---

## [1.0.0-alpha.8] - 2026-11-19

### Added / Добавлено
- **Автоматизация релизов и замки версий**:
  - GitHub Actions workflow `release.yml` автоматически публикует релиз и артефакты при пуше тега `v*` с fail-fast проверкой соответствия версии манифесту и CHANGELOG.
  - Замок паритета бейджей версий в `README.md` и `README.ru.md` в `tests/test_integrity.py`.
- **Защита от Anchoring Bias и детекция среды выполнения (Step 89)**:
  - Автоопределение хост-харнесса (`detect_host_harness`) в `scripts/inspect_meta_project.py` и `scripts/verify_identity.py`.
  - Инвариант самоидентификации среды Step 0 в `init-meta-project` и Rule 11 (Anti-Anchoring Invariant) в системных промптах ролей.
- **Волна I — Audit Response III**:
  - Честный CLI-парсинг гейта границ (префиксные глаголы `python/pytest/git/pip`, разбор списков через запятую).
  - Верифицируемый `--read-only` через `sys.addaudithook`.
  - Замок 100% покрытия границ дерева репозитория (`--audit-tree`).
  - Автоматизация зеркалирования чистой дистрибуции `scripts/sync_dist_branch.py`.

### Fixed / Исправлено
- Исправлена совместимость CI-матрицы с Python 3.10 (`pyflakes==4.0.3`).
- Исправлена работа `scripts/sync_dist_branch.py` с `git ls-tree` и путями исключений.

---

## [1.0.0-alpha.7] - 2026-11-17

### Added / Добавлено
- **Волна P — Plugin Packaging: установка в один комманду через три канала**:
  - **Три манифеста каналов**: `plugin.json` (Agent Plugins 1.0.0), `.claude-plugin/plugin.json` (Claude Code plugin), `.claude-plugin/marketplace.json` (маркетплейс) — версионные замки приравнивают `version` обоих манифестов к `framework_version` релизного манифеста (single source of truth).
  - **Лицензионно-совместимый frontmatter** во всех девяти скиллах (`license`, `compatibility`) — требование плагинных каналов; ресурсные копии ресинхронизированы (0 drift).
  - **Каналы установки в README** (EN/RU): one-command пути для Claude Code plugin, Agent Plugins и skills.sh.
  - **CI-валидация формата** манифестов (pinned, non-blocking — Default Closed Tooling); zero dual-canon: скрипты остаются в корне репо, requires-граф — честная декларация зависимостей (per-skill embedding отклонён по уроку волны G).
  - `framework_version` = `1.0.0-alpha.7` (= тег = оба plugin-манифеста).

### Fixed / Исправлено
- **D7 (Step 86)**: частичное использование тройки sanction-флагов гейта падало сырым TypeError в глубине sanction-ридера (`open(NoneType)`); fail-closed сохранён, поверхность — чистая argparse usage error (rc=2) с именованием недостающих флагов.

---

## [1.0.0-alpha.6] - 2026-11-17

### Added / Добавлено
- **Волна G — Context Economy II и гигиенический хвост**:
  - **manage-slim (lane S, init-P2 паттерн)**: встроенные team-шаблоны вынесены в `skills/manage-meta-project/resources/` (байт-копии `templates/team/*`); SKILL.md сокращён 394 → ~230 строк с сохранением контракта загрузки ресурсов (конверт `MISSING_RESOURCE`), таблицы 5 операций и инвариантов топологии; `sync_templates` перевёл manage с EMBEDDED_TARGETS на RESOURCE_TARGETS; манифест вырос до 12 ресурсных компонентов (kind `resource`, requires manage-скилл) — runtime-layout маппинг движка покрывает их без изменений.
  - **`--facts-digest` (lane I)**: `inspect_meta_project` отдаёт детерминированный компактный JSON-отпечаток «проверенных фактов» (состояние репо, sha256 пяти срезов + реестра, матрица возможностей, версия тулинга); байт-стабилен на одинаковых входах; zero-write; ground-скилл: застэшенный дайджест заменяет перечитывание неизменённых срезов, несовпадение называет ровно те срезы, которые стоит перечитать.
  - **Словарь примитивов (lane D)**: `docs/primitives.md` — 4 повторяющиеся операции, смаппленные на работающие реализации (survey → `inspect_meta_project`, identity admission → `verify_identity.evaluate_actor_admission`, report intake → `manage_reports.evaluate_manage_intake`, observation recording → `record_obs.record_observation`).
  - **Канон документации (lane D)**: section-map drift устранён (decommission — канонические 8 секций паспорта; scan — фактический проверяемый набор секций); tune-поля протокола переведены на английский (артефактные поля, двуязычная-интервью-исключение не применяется).
- **Манифест**: `framework_version` = `1.0.0-alpha.6` (= тег).

### Removed / Удалено
- **Мёртвый код движка (lane H, U4/U10)**: `BaseUnavailableError` (никогда не поднимался) и `_atomic_write_text` (не вызывался) удалены; grep-lock тест против регенерации; мёртвый флаг `--full` команды `check` снят вместе с остатками парсинга.

### Fixed / Исправлено
- **EOL false-drift контракт (lane H)**: LF-запись в lock + CRLF-копия в рабочем дереве (симуляция свежего чекаута с autocrlf) больше не даёт ложный `drifted` — `check`/`plan` отдают диагностическое `eol_normalized: true`, когда LF-нормализованные байты совпадают с записью lock; подделка контента по-прежнему детектируется (EOL-флип — не тамперинг; семантика lock/installed_sha неизменна).

### Known Limitations / Известные ограничения
- SHA-привязанная авторизация Red-Zone правок мейнтейнером — [ОБНОВЛЕНО 2026-11-18] реализована волной H (механизм `.github/red-zone-sanction.json` + проверка пре-пуш base + push-actor, 13 adversarial тестов); Branch Protection: single required check **`All Checks Green`** (агрегат `all-checks` переименован) — действие владельца.
- Ресурсные байт-копии — parity с нормализацией EOL (контракт lane H); CRLF-writer синхронизатора — вне волны.

---

## [1.0.0-alpha.5] - 2026-11-17

### Added / Добавлено
- **Волна F — периметр безопасности (Security Perimeter)** — по внешнему аудиту v1.0.0-alpha.4 (7.5/10) и дополнению аудитора, триаж принят владельцем:
  - **Периметр движка обновления (lane FX, adversarial RED-first)**: сдерживание обхода путей для source/компонентных путей; отказ от подделанных байтов кеша (sha256-mismatch); исключение параллельного `apply` блокировкой; injected argv и мёртвый git — fail-closed; защищённое состояние с конвертами диагностики (26 состязательных тестов).
  - **Периметр отчётов (lane FR)**: отказ небезопасных идентификаторов, упрочение сериализации, исключение параллельной записи, структурные конверты (34 теста); схемы init/manage-отчётов обновлены.
  - **Консолидация `_common.py` (lane FC, ADR #22)**: общий модуль (`_error_envelope`, `_utc_now_iso`, git-subprocess helper, lock helper); все утилиты мигрированы на общие помощники; в манифесте граф зависимостей `requires` (прецедент: inspect/manage) — `_common` зарегистрирован как компонент, импортёры объявляют ребро; контракт закреплён тестами (single-source wiring, duplication lock).
  - **CI (lane FD, Red Zone — санкционировано планом, trusted-base не ослаблен)**: leg `windows-latest` × Python 3.12; **стабильный aggregate-job `all-checks`** поверх четырёх матричных имён + windows leg — одно имя для required checks; smoke-проверка rc-контракта `check` на синтетических репо (0 up-to-date / 1 updates-found); шаг `verify_identity --check`.
  - **Паспорт**: два новых North Star — Default Closed Tooling и Adversarial Testing Invariant (устранено живое нарушение собственного sync-инварианта).
- **Манифест**: `framework_version` = `1.0.0-alpha.5` (= тег).

### Fixed / Исправлено
- Документационный дрейф: бейджи README на линию релиза, карта CONTRIBUTING → 8 скриптов, D2 помечен resolved-in-alpha.3, snapshot-маркеры на исторических документах, устаревший оверрайд 2026-11-06 закрыт с резолюцией; сырой бэклог-чат перемещён в `docs/archive/`, структурные диспозиции — `docs/backlog-astra-dispositions.md`.
- Гигиена: редактирование остаточных machine-username вхождений в `.agents/**` → `machine username (redacted)`; NOTE-dedup в tasks.md (рецидив исправленного дефекта).
- Тесты: дедупликация байт-дубликата drift-теста; live-repo `--write` тесты переведены на temp-clone фикстуры; alpha-хардкод заменён локом «манифест == последний заголовок CHANGELOG»; устранён мёртвый класс — без ослабления ассертов.

### Known Limitations / Известные ограничения
- CRLF-конверсия ресурсных байт-копий и writer'а синхронизатора — вне волны (parity с нормализацией).
- Механизм SHA-привязанной авторизации Red-Zone правок мейнтейнером — открыт; **Branch Protection упростился**: с агрегатом `all-checks` достаточно одного required check имени.

---

## [1.0.0-alpha.4] - 2026-11-16

### Added / Добавлено
- **Волна E — экономия контекста (Context Economy)**:
  - **Компактные проверяемые форматы (lane T)**: шаблоны срезов `architecture.md` (depends-on колонка карты компонентов, условные e2e-флоу) и `tasks.md` (правило чекпоинтов `- [>]`) ужаты без потери верифицируемых инвариантов; текст init-скилла сокращён с ресинхронизацией встроенных блоков.
  - **Канон делегирования и маршрутов (lane C)**: Execution Routes (short/normal/extended — по последствиям и неопределённости; обязательные проверки согласованного сценария сохраняются всегда) и указатель на маршрутизацию делегирования в manage-meta-project (Phase 2 Execution Routing); tune-отчёты несут блок стоимости (`cost`: rereads, tool_calls, handoffs, rework, wall_time_s).
  - **Единые конверты ошибок (lane E)**: утилитарный пояс (check_boundaries, verify_identity, inspect_meta_project, manage_reports, record_obs, sync_templates, update_meta_project, compact_memory) отдаёт структурированную диагностику (код + сообщение + следующий шаг) вместо «голых» строк; compact_memory защищает чекпоинт-строки `- [>]` как блоки активной работы.
  - **Пилот ленивой загрузки init (lane P, evidence-gated)**: канонические источники вынесены в `resources/` скилла (байт-копии через sync_templates); явный контракт загрузки — повторная проверка исправной установки не читает шаблоны, чистая инициализация читает только необходимые, путь нового харнесса — только свою процедуру; отсутствующий обязательный ресурс блокирует зависимый шаг с конвертом `MISSING_RESOURCE`. Ресурсы объявлены в манифесте как новый сорт компонентов (`kind: resource` с зависимостью от init-скилла); `framework_version` = `1.0.0-alpha.4` (= тег).

### Known Limitations / Известные ограничения
- Ресурсные байт-копии чувствительны к CRLF-конверсии чекаута (`core.autocrlf`): parity проверяется с нормализацией переводов строк; конвертация writer'а синхронизатора остаётся вне волны.
- SHA-привязанная авторизация Red-Zone правок мейнтейнером — [ОБНОВЛЕНО 2026-11-18] реализована волной H этой же линейки (см. Added — волна H); Branch Protection на `main` — ручное действие владельца: single required check **`All Checks Green`** (агрегат; четыре матричных имени больше не нужны).

### Added / Добавлено — волна H (в этой же линейке, между alpha.6 и alpha.7)
- **SHA-привязанная санкция мейнтейнера (roadmap 7.2.2 п.4)**: `.github/red-zone-sanction.json` едет во входящем пушe, но верифицируется против пре-пуш base SHA (инвалидация при каждом новом пушe автоматична); push-actor дважды сверяется с авторизованным мейнтейнером; explicit-path покрытие, Default Deny не санкционируется; 13 adversarial тестов (`test_red_zone_sanction.py`).
- **Dist-гварды CI**: trusted-base шаги и identity-шаг скипаются на дистрибутивных ветках (`hashFiles(.agents/**)`) — чистый main гоняет тесты и parity без boundary-политики.
- **sync absent-mirror контракт**: дистрибутивное дерево без `.agents/skills/` валидно (mirror-parity применяется только при наличии зеркала).
- **`.gitattributes` `* text=auto eol=lf`**: корневой фикс CRLF-квирка (консистентные LF-чекауты).

---

## [1.0.0-alpha.3] - 2026-11-16

### Added / Добавлено
- **Волна D — целостность состояния и периметр движка обновления**:
  - Офлайн-фоллбэк кеша (D2): точный SHA + мёртвый origin + интегральный кеш теперь применяется через CLI (`origin=cache`); не-SHA ссылки по-прежнему отклоняются.
  - Расширение базовых кандидатов (D6): пиннинг-бандл участвует в подборе базы (повторный `apply` того же SHA больше не принуждается к `needs_base`), база берётся из origin-истории по lock-записи при смене пина.
  - Маппинг на runtime-layout: обновления движка попадают в раскладку, развёрнутую init (`.agents/skills/`), по авторитету записанных целей — вместо дублирования корневых копий.
  - Целостность согласованного плана: `apply` сверяется с `.agents/update-plan.json`, зафиксированным в update-отчёте (`approved_plan_file`).
  - `--adopt-existing`: усыновление init-скаффолда по sha-match при первом запуске движка; режим сводки плана вместо дампа полного содержимого.
  - Фоллбэк чтения манифеста: `manifest.json` → `templates/release_manifest.json` в origin.
- **Контракты: манифест приведён к машиночитаемому виду (D4/D5)**: 32 файловых компонента вместо directory-kind групп (интегральный-bundle контракт движка), включая сам `scripts/update_meta_project.py` (установка может обновить свой обновлятор); `framework_version` поднят до `1.0.0-alpha.3`.
- **Санкционирование Red Zone — сузилось**: scoped-овермайт `META_PROJECT_ALLOW_RED_ZONE=1` в pre-commit хуке (только явная единица, fail-closed; Default Deny никогда не пропускается) — административный `--no-verify` больше не нужен; SHA-привязанная авторизация мейнтейнера остаётся открытым пунктом.
- **tune-отчёты через CLI** и усиление допуска manage: `verify_declared_registry_delta` сверяет заявленные изменения с восстановленным базлайном реестра.
- **Единая категорийная шкала record_obs (D8)**: 16 категорий, документация скилла и движок синхронизированы (parity-тест doc==engine); легаси-теги живых баз (`deps`, `db`, `api`, `test`, `env`…) остаются принятыми.
- **Скаффолд init доставляет `.gitignore`** — соседний `.lock` от record_obs больше не ловит Default Deny на первых коммитах.

### Fixed / Исправлено
- D7: маркеры `local_repo_data` в кодовой форме (`# local_repo_data:TAG`) теперь распознаются наравне с HTML-комментариями — адаптации помеченных `.py` больше не дают жёсткий конфликт.

### Known Limitations / Известные ограничения
- SHA-привязанная авторизация санкционированных Red-Zone правок мейнтейнером — открыта (овермайт решает локальную эскалацию, не CI-доказательство).
- Кроссплатформенная CRLF-конверсия записи глобальных кешей скиллов (`sync_templates --global-skills --write` на Windows) — задокументирована в observations, вне волны.
- Branch Protection на `main` — по-прежнему требует ручного действия владельца (4 матричных имени required checks / aggregate-job, review+dismissal, запрет force-push).

---

## [1.0.0-alpha.2] - 2026-11-15

### Added / Добавлено
- **Управляемый движок обновления (волна 0.9.0, ADR #21)**: `scripts/update_meta_project.py` — SHA-пиннинг (произвольный ref разрешается ровно в один commit SHA; весь комплект компонентов материализуется строго из него), интегральный кеш с объявленным происхождением (частичный кеш отвергается, смешивание ревизий запрещено), zero-write `check`/`plan`, атомарный `apply` с журналом отката и update-отчётом, `restore` собственных изменений движка; `Bundle.base` сверяется по sha256 из lock (пустая база → `needs_base`, никогда не «safe merge» вслепую). Fetch бандла — через `git cat-file blob` (иммунитет к LF/CRLF-конверсии `git archive` на Windows).
- **Контракты компонентов: манифест ≠ lock (ADR #21)**: канонический манифест релиза `templates/release_manifest.json` (все доступные компоненты, типы, зависимости, миграции) и проектный lock `.agents/framework-lock.json` в целевых репозиториях (фактически установленное подмножество с sha256 каждого компонента); минимальный скаффолд остаётся валидной установкой, количество компонентов не заморожено. Релизы — слой удобства выбора версий, а не предусловие SHA-пиннинга.
- **Типы отчётов update и tune**: `scripts/manage_reports.py` расширен до `--type {init,manage,update,tune}` (на `latest`/`verify`); схемы `templates/reports/update_report.json` и `templates/reports/tune_report.json`; completed update-отчёт запрещает незакрытые конфликты.
- **Переработка `ground-meta-project` (Part 2)**: двухрежимный навык восстановления контекста и диагностики дрейфа — семантические триггеры вместо механических счётчиков, выборочное чтение канонических источников, идентичность через валидатор (сессия/пользователь назначает роль — реестр не подбирает агенту новую), условное продолжение вместо безусловной остановки; восстановление цели/состояния/идентичности/полномочий после смены сессии, переносов, обновлений и компакции.
- **Переработка `tune-meta-project` (Part 3)**: evidence-based калибровка вместо механических эвристик — разделение фактов и гипотез, проверяемые предложения через manage/update/decommission, верификация эффекта, гарантия повторяемости, read-only инвариант анализа, интеграция tune-отчётов.
- **Семантический Circuit Breaker и матрица ответственности скиллов**: паспорт, канонические шаблоны и системные промпты всех ролей переведены на семантический сигнальный инвариант (повторно падающие правки одного дефекта или регрессии в соседнем коде → обязательная трассировка пути данных; нормальный TDD-цикл нарушением не считается); добавлена матрица owns / must-not-do для init / manage / update / ground / tune.
- **Контрактные lock-in тесты волны**: +13 тестов в `tests/test_audit_regressions.py` (канон без механических счётчиков; контракты ground ×5; контракты tune ×7) и 17 тестов движка в `tests/test_update_meta_project.py`; итог серии — 197/197.
- **Набор навыков жизненного цикла репозитория (Tri-Skill Lifecycle Suite)**:
  - skills/scan-meta-project/ — навык экспресс-сканирования (--shallow) и глубокого аудита (--deep) целостности мета-знаний, проверки 100% покрытия границ и поиска слепых зон.
  - skills/tune-meta-project/ — навык калибровки и оптимизации агентной среды: диагностика трения Git, адаптация топологии ролей и кристаллизация фундаментальных инвариантов (не более 3 North Stars).
  - skills/update-meta-project/ — навык безопасного обновления фреймворка с GitHub или локального кэша с сохранением всех проектных данных в блоках local_repo_data.
- **Детектор архитектурного дрейфа (Architecture Drift Warning)**:
  - Эвристика мягкого предупреждения в scripts/check_boundaries.py: неблокирующее предупреждение при добавлении кодовых модулей (src/**, app/**, lib/**, skills/**) без актуализации architecture.md.
- **Регламент Definition of Done (Silent Pre-Close Checklist)**:
  - Обязательный чек-лист в системных промптах ролей (templates/team/system_prompt.md и активных промптах): актуализация architecture.md, закрытие рисков в weak_spots.md и фиксация телеметрии в profile.md.
- **Синхронизация глобального кэша навыков харнесса (Step 61)**:
  - Режим `--global-skills` в `scripts/sync_templates.py` для публикации всех канонических навыков в глобальный кэш харнесса (например, `~/.gemini/config/skills/`) поверх локального зеркала `.agents/skills/`.
- **Параллельная мультихарнессная установка**:
  - Активация второй параллельной установки `zc-main` (harness `zcode`) с полным трио ролей и отчётами сценариев в `.agents/reports/zc-main/` — практическое подтверждение протокола Scenario 4 (`HEALTHY_NEW_HARNESS`).

### Fixed / Исправлено
- **Полное устранение находок внешнего аудита коммита `38deed9` (стадии S2–S9, Steps 62–64)**:
  - S2 (гейт границ и CI): fail-closed git-запросы в `scripts/check_boundaries.py`, `--no-renames`, область действия `--repo-root`, парсинг переименований в режиме status; `ci.yml` переведён на доверенную базовую ревизию (гейт и политика материализуются из зафиксированного base SHA, пустой diff — явный отказ, LICENSE исключён из push paths-ignore); владелец закреплён в `CODEOWNERS` (`@vlv-code`).
  - S3 (идентичность): энумы схемы и статусов реестра `.agents/meta-project.json`, сопоставление харнесс↔установка, структурированная диагностика корня, валидность реестров без команды, `planned` ≠ допуск.
  - S4 (инспектор): 8-е каноническое состояние `CONTEXT_UNRESOLVED`, обязательная валидность паспорта и реестра для HEALTHY-статусов, возможности ролей в рамках конкретной установки, корректный учёт worktree toplevel и хуков.
  - S5 (manage intake): движок допуска `evaluate_manage_intake`, контроль свежести по отпечаткам входных данных, сдерживание относительных указателей, запрет перезаписи `run_id`, surfaced latest-attempt, идентичность проекта из реестра, отказ для отчётов со статусом completed и пустым сценарием.
  - S6 (документация): переименование `--component` → `--path` в `scripts/record_obs.py` и всех зеркалах (паспорт, шаблон, скиллы).
  - S8 (pre-commit хук): диспетчер с исполнением легаси-хука отдельным процессом, поддержка worktree и `core.hooksPath`, детекция конфликта с внешними менеджерами хуков.
  - S9 (память): вставка строк внутрь таблицы, подавление точных дубликатов, атомарная запись, lock-free `--dry-run`, дедупликация NOTE с возвращением осиротевших записей, fail-closed `--write` с повторной верификацией в `sync_templates.py`.
  - RED-базлайн воспроизведения зафиксирован в `tests/test_audit_regressions.py` (42 теста: 39 RED-воспроизведений + 3 lock-in) и `docs/audit_38deed9_regressions_baseline.md`; независимая верификация Гвардиана (Step 64) на до-фиксном экспорте `38deed9`: GREEN достигнут без ослабления ассертов; итог — 161/161 тестов, 0 drift, 100% покрытия границ (128 файлов), живая приёмка §10 пройдена.
- **Закрытие послеприёмочного хвоста аудита (Step 65)**: CLI `manage --action create` в `scripts/manage_reports.py` теперь проверяет существование init-запуска на диске и прогоняет его через `evaluate_manage_intake` (fail-closed rc=1 со структурированными ошибками) — прежнее известное ограничение снято; переработан `resolve_team_topology` по приоритетам §5/§6 аудита (явный `collaboration_model` не понижается LOC-эвристикой, `specialized_swarm` → `supported:false`, противоречивые пожелания попадают в список конфликтов); закреплено CLI-уровневым состязательным тестом `test_manage_create_cli_enforces_intake` и 3 RED-first тестами приоритета топологии (165/165).
- Кроссплатформенная безопасность вывода: замена Unicode-эмодзи в stderr/stdout check_boundaries.py на ASCII-маркеры для предотвращения UnicodeEncodeError в консолях Windows (cp1251).
- Относительные пути и ссылки на корневые документы в документации docs/.
- Включение обязательного ключа --audit-tree в GitHub Actions CI воркфлоу для проверки 100% покрытия файлов репозитория.

### Known Limitations / Известные ограничения
- **D2 (открыто, weak_spots §3)**: офлайн-путь через кеш недостижим из CLI `update_meta_project.py apply` — ref повторно резолвится по недоступному origin до обращения к `--cache-dir`; библиотечный контракт корректен и покрыт юнит-тестами. План исправления зафиксирован.
- **Санкционирование Red-Zone правок (открыто, ADR #21 п.4)**: подтверждение пользователя + локальный `--allow-red-zone` — временный локальный механизм, не доказывающий разрешение в CI; до создания SHA-привязанной авторизации движок обновления отказывает в автоматическом изменении защищённых компонентов и сообщает ручной путь.
- **Branch Protection на `main` не настроен** (`protected: false`): required checks матрицы, обязательный review с dismissal и запрет force-push — требуется действие владельца (роадмап §8.4).
- **Перезагрузка инструкций харнессом** после обновления не автоматизирована: живая сессия может нести до-волновой текст инвариантов, пока канон репозитория уже обновлён — перезапуск сессии/харнесса вручную.

---

## [1.0.0-alpha.1] - 2026-11-10

### Added / Добавлено
- **Машинный контроль границ и защита репозитория (Boundary Gate CLI & CI Enforcement)**:
  - Разработка zero-dependency утилиты `scripts/check_boundaries.py` на чистом Python 3.10+ stdlib для инспекции `git diff` локально и в GitHub Actions CI.
  - Поддержка трех зон ответственности: Зеленая (свободная модификация), Желтая (регрессионные тесты, шаблоны, форматирование с запретом ослабления `assert`), Красная (паспорт `AGENTS.md`, базы данных, секреты, миграции, CI/CD).
  - Реализация жесткого инварианта Default Deny (Черная зона): любые неклассифицированные файлы верхнего уровня блокируют коммит с кодом 1.
  - Режим `--audit-tree`: полное сканирование дерева репозитория с гарантией 100% покрытия директорий и обнаружением слепых зон.
  - Режим `--install-hook`: автоматическая генерация исполняемого кроссплатформенного pre-commit хука в `.git/hooks/pre-commit` для превентивной блокировки коммитов с нарушениями границ.
  - Устранение утечки `AGENTS.md` в Green Zone при наличии поясняющих комментариев в скобках.
  - Дифференциация тестов: специфичные маски файлов (`tests/test_*.py` в Green) имеют приоритет над общими масками каталогов (`tests/**` в Yellow).
  - Включение обязательного шага Boundary Gate в матричный CI (`.github/workflows/ci.yml`) для Python 3.10, 3.11, 3.12, 3.13.
- **Защита от деградации контекста и компактификация памяти (Context Rot Shield & Memory Compaction)**:
  - Разработка zero-dependency утилиты `scripts/compact_memory.py` для автоматической ротации разросшихся таблиц `.agents/project_knowledge/observations.md` (>20 строк) и выполненных задач `tasks.md` в архивные файлы каталога `.agents/project_knowledge/archive/`.
  - Механизм постоянных инвариантов `[pin]`: записи в `observations.md` с тегом `[pin]` (архитектурные правила, платформенные нюансы) перманентно удерживаются в активной таблице и защищены от архивации.
  - Поддержка dry-run режима (`--dry-run`) для безопасного предпросмотра изменений в CI и при локальном тестировании.
- **Автоматическая синхронизация шаблонов и паритет навыков (Template Injection & Skill Parity Synchronizer)**:
  - Разработка zero-dependency утилиты `scripts/sync_templates.py` для устранения проблемы «трёх копий» шаблонов.
  - Автоматическая инъекция канонических шаблонов из `templates/` во встроенные строковые блоки навыков `skills/init-meta-project/` и `skills/manage-meta-project/`.
  - Обеспечение строгого 1-в-1 зеркалирования канонических файлов `skills/` в локальное рабочее окружение `.agents/skills/`.
  - Режим `--check`: запуск в составе `tests/test_integrity.py` и GitHub Actions CI с кодом 1 при обнаружении любого дрейфа.
  - Режим `--write`: автоматическое синхронное обновление всех зависимых копий на месте.
- **Командный трекинг задач и расширение инициализации (Task Provenance & Target Scaffolding)**:
  - Внедрение стандартизированного среза `.agents/project_knowledge/tasks.md` для фиксации активных целей, задач и делегированных шагов с ролевым авторством `[agent-id @ ISO_DATETIME]`.
  - Включение `tasks.md` в Directive Meta-Knowledge Protocol в канонических шаблонах `templates/AGENTS.md` и `templates/global/AGENTS.md`.
  - Расширение навыка `skills/init-meta-project/`: автоматическая доставка исполняемых скриптов обвязки `scripts/check_boundaries.py` и `scripts/compact_memory.py` в целевые репозитории при инициализации в режиме Shared Setup.
  - Дополнение карт репозитория в `CONTRIBUTING.md` и `CONTRIBUTING.ru.md` каталогом `scripts/` и полным набором из 6 автономных навыков.
- **Комплексный тестовый контур (Integrity & Unit Test Suite)**:
  - Расширение набора автотестов до 47 проверок (100% прохождение без внешних зависимостей на чистом Python 3.10+ stdlib).
  - Добавлены модульные тесты гейта границ `tests/test_check_boundaries.py` (парсинг зон, маски glob, приоритеты, CLI, аудит дерева, установка хуков).
  - Добавлены модульные тесты компактификации памяти `tests/test_compact_memory.py` (ротация наблюдений, удержание `[pin]`, архивация задач).
  - Добавлены модульные тесты синхронизатора шаблонов `tests/test_sync_templates.py` (инъекция шаблонов, обратные кавычки, паритет директорий).
- **Архитектурные инварианты и надежность сред (Polyglot Monorepo Remediation & Platform Invariants)**:
  - Реализация инварианта Default Deny (Black Zone / Unmapped Paths) в `templates/project_knowledge/boundaries.md` и покрытие тестом `test_boundaries_default_deny_invariant`.
  - Добавление инвариантов Circuit Breaker и Target State Audit в шаблон системного промпта (`templates/team/system_prompt.md`).
  - Введение обязательного сквозного моделирования потоков данных (Pre-Flight Flow Tracing) в архитектурный шаблон (`templates/project_knowledge/architecture.md`).
  - Правила Polyglot Isolation, Mandatory Dispatcher и Zero Unmapped Dirs в навыках `init-meta-project` и `manage-meta-project`.
  - Добавление процедурного навыка декоммиссии и архивации ролей `skills/decommission-meta-project/` (поддержка безопасного переноса контекста в `.agents/team/archive/`).
  - Добавление процедурного навыка экстренного заземления `skills/ground-meta-project/` (остановка хаотичных правок, зум-аут и рекалибровка контекста).
  - Развертывание и регистрация канонической компактной триады ролей (`agent-dev-lead`, `agent-quality-guardian`, `agent-github-steward`).
- **Синхронизация документации и CI/CD (Code-to-README Parity & CI Optimization)**:
  - Синхронизация `README.md` и `README.ru.md`: добавление `skills/decommission-meta-project/`, среза `tasks.md`, шаблона `system_prompt.md` и оркестровки команды в дерево структуры и быстрый старт.
  - Оптимизация триггеров CI в `.github/workflows/ci.yml`: удалена маска `**.md` из `paths-ignore`, обеспечен запуск проверок при пушах изменений в навыки (`skills/**`) и шаблоны (`templates/**`).
- **Локализация экосистемы на английский язык и двуязычный фасад (English Ecosystem Localization & Bilingual Facade)**:
  - Полный перевод канонических шаблонов (`templates/`) и процедурных навыков (`skills/`) на английский язык как канонический.
  - Локализация активного окружения агентов (`AGENTS.md`, `.agents/`).
  - Создание двуязычного публичного фасада репозитория: `README.md` и `CONTRIBUTING.md` (английский канон) с русскоязычными версиями `README.ru.md` и `CONTRIBUTING.ru.md`.
  - Адаптация тестов целостности (`tests/test_integrity.py`) для поддержки англоязычных и двуязычных контрактов секций и зон.
  - Приведение шаблонов задач и pull requests (`.github/pull_request_template.md`, `.github/ISSUE_TEMPLATE/`) к единообразной англоязычной терминологии.

---

## [1.0.0-alpha] - 2026-11-06

### Добавлено
- **Базовая двухуровневая архитектура контекста агентов**:
  - Корневой навигатор `AGENTS.md` (North Stars, базовые инварианты, делегирование навыкам).
  - Каталог мета-знаний `.agents/project_knowledge/` с прогрессивным раскрытием контекста.
- **Шаблоны мета-знаний и команды (`templates/`)**:
  - `boundaries.md`: Разграничение зон ответственности через машиночитаемые glob-паттерны (зеленая, желтая, красная зоны).
  - `architecture.md`: Верхнеуровневый срез компонентов, потоков данных и инвариантов состояния.
  - `weak_spots.md`: Реестр хрупких модулей, рисков рантайма и технического долга.
  - `observations.md`: Накопительный журнал граблей и находок агентов (атомарная запись в 1 строку таблицы).
  - `tasks.md`: Командный трекинг задач с авторскими таймстемпами и блоком делегирования.
  - `team/`: Шаблоны паспорта роли (`profile.md`) и приватных заметок роли (`notes.md`).
- **Процедурные навыки (`skills/`)**:
  - `init-meta-project` (ранее `init-project-agent`):
    - Двухпроходная инициализация репозиториев (Паспорт -> Срезы).
    - Обязательный чек-лист чтения критических модулей (Core Inspection Checklist).
    - Протокол атомарной выгрузки знаний без дублирования (In-Memory Synthesis Flush).
    - Режим безопасного неразрушающего аудита и дооснащения существующих репозиториев (Non-Destructive Update).
  - `manage-meta-project`:
    - Аудит репозитория и формирование специализированной команды агентов (`.agents/team/`).
    - Матрица детекции 13 ролей (включая дефолтного воркера `agent-general-worker`, оркестровый, продуктовый и инженерный слои).
    - Контроль неактивных ролей (Role Pruning / Garbage Collection) через `agent-meta-guardian`.
    - Регламенты взаимодействия: User-Driven Dispatch, User-Mediated Handoffs (лимит hops=2), доказательный арбитраж, монополия на приватные заметки (`notes.md`) и неприкосновенность общих пометок.
  - `record-observation`: Регламентированная запись находок в `observations.md` с контролем дубликатов и размера.
  - `sync-architecture`: Анализ манифестов и точек входа с актуализацией карты компонентов.
- **Документация и эмпирическая база (`docs/`)**:
  - `decisions_and_roadmap.md`: Архитектурные решения ADR #1–#6 и перспективный роадмап.
  - `test_report_alpha_skill.md`: Полный отчет по эмпирическим тестам 1–6 на реальном проекте Telegram-бота.
  - `temporary_overrides.md`: Журнал временных калибровок правил агента.
- **Инфраструктура репозитория**:
  - Автоматические тесты целостности метаданных и навыков (`tests/test_integrity.py`).
  - CI-пайплайн GitHub Actions (`.github/workflows/ci.yml`).
  - Шаблоны сообщений об ошибках, запросах функций и Pull Request.
  - Файлы стандартов открытого исходного кода (`LICENSE`, `CONTRIBUTING.md`, `.gitignore`).

[unreleased]: https://github.com/vlv-code/meta-project/compare/v1.0.0-beta.8...HEAD
[1.0.0-beta.8]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.8
[1.0.0-beta.7]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.7
[1.0.0-beta.6]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.6
[1.0.0-beta.5]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.5
[1.0.0-beta.4]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.4
[1.0.0-beta.3]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.3
[1.0.0-beta.2]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.2
[1.0.0-beta.1]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-beta.1
[1.0.0-alpha.9]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.9
[1.0.0-alpha.8]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.8
[1.0.0-alpha.7]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.7
[1.0.0-alpha.6]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.6
[1.0.0-alpha.5]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.5
[1.0.0-alpha.4]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.4
[1.0.0-alpha.3]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.3
[1.0.0-alpha.2]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.2
[1.0.0-alpha.1]: https://github.com/vlv-code/meta-project/releases/tag/v1.0.0-alpha.1
