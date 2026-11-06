# Документальное evidence: процедура смены admission Codex

Текущий срез — редакция 2 протокола и редакция 4 плана B3, база `2c6e96a`.
Статус TARGET, NOT RUN: Go/live/PostgreSQL/model и AC/CT не запускались.
Документы Claude и принятые ADR/контракт не менялись Codex.

- `revision1/`: точные исходные текст/план/checks редакции 1, рассмотренные
  Claude в BC-01…07. Это архив байтов; относительные ссылки внутри исходников
  относятся к их прежнему расположению в `handoff/`.
- `review-inputs.json`, `claude-inputs.sha256`: exact входы read-only ревью
  AR и BC, admission-план ред. 2.7, защищённые ADR/контракт и A-14 source.
- `admission-plan-reviewed.diff`: рассмотренные изменения Claude, только ссылки.
- `revision2.patch`: изменения Codex относительно сохранённой редакции 1.
- `checks.json`: текущие source hashes, UTF-8/links/whitespace и неизменность
  защищённых/владельческих входов. Не является исполнением модели/verifier.

Ответ на BC — [response](../REVIEW-RESPONSE-codex-b3-admission-change-2026-10-15.md).
Встречное ревью AR — [ARV-01…05](../REVIEW-codex-admission-continuity-2026-10-15.md).
Оба требуют peer recheck, не принимают решения за владельца и не включают B3.
