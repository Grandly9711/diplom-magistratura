# Задание Copilot: матрица AS-IS / TARGET / FUTURE для старого плана (G03, 29.09.2026)

Подготовил: Claude. Diff полностью проверяет ведущий (Claude или Astra) до интеграции. Copilot **не принимает решений** о приоритете документов: правило приоритета задано ниже.

```text
Goal and status: одна таблица-инвентаризация расхождений между docs/master-architecture-plan.md (старый план) и актуальными ADR/контекстом A′. Документация; код не меняется.
Read (в этом порядке):
  - handoff/START-HERE.md
  - handoff/ADR-2026-09-29-GITOPS-SCALE.md
  - handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md
  - handoff/ADR.md
  - handoff/AGENT-CONTEXT.md
  - handoff/README.md, только таблица инвариантов (строки ~146–172)
  - handoff/POTENTIAL-BUGS-AND-GATES.md, строка G03
  - docs/master-architecture-plan.md (объект инвентаризации)
Allowed paths:
  - docs/AS-IS-TARGET-MATRIX-2026-09-29.md (новый файл, единственный)
Forbidden edits: любые существующие файлы, включая docs/master-architecture-plan.md и handoff/*; любой код.
Inputs — правило приоритета (не менять):
  1. Более поздний ADR важнее более раннего; ADR 29.09 > ADR 28.09 > AGENT-CONTEXT > README > docs/master-architecture-plan.md.
  2. AS-IS устанавливается только по коду и тестам этого дерева (grep по internal/, scripts/), не по документам.
  3. TARGET — принятое в ADR/AGENT-CONTEXT для A′; FUTURE/OUT — явно названное так и не отменённое более поздним ADR (Argo CD/CRD и масштабирование отменены ADR GITOPS-SCALE как FUTURE — теперь TARGET продукта).
Format:
  Заголовок, одна строка о назначении и дате, затем таблица с колонками:
  | # | Тема | Старый план (файл:строка, цитата ≤15 слов) | Актуальный источник (файл:строка) | Статус: AS-IS / TARGET / FUTURE-OUT / УСТАРЕЛО | AS-IS в коде (путь или «нет») |
  Минимум покрыть темы: хранилище (SQLite vs PostgreSQL), TTL/delete, Onion/I2P/Tor транспорты, роль ML/Advisor, Argo CD/CRD, масштабирование/HA, Helm/Skaffold/Kompose, аттестация результата, имя Witness/ObservationWitness, cluster identity, update-context/context.
  После таблицы — раздел «Неясно» со списком мест, где правило приоритета не даёт однозначного ответа (без собственного вывода).
Acceptance:
  - каждая строка имеет ссылку файл:строка на обе стороны (или «нет в старом плане»);
  - колонка AS-IS подтверждена командой grep, приведённой в отчёте;
  - ни один существующий файл не изменён (`git`-диффа нет: сравнить списком изменённых файлов);
  - UTF-8, русский текст.
Deliver: новый файл, список grep-команд для колонки AS-IS с их выводом (кратко), список «Неясно».
Stop and ask the lead, если найдёте противоречие между двумя ADR от 29.09 или место, где правило приоритета приводит к ослаблению safety-требования.
```
