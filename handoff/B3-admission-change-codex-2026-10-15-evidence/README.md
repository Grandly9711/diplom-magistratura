# Документальное evidence: процедура смены admission Codex

Текущий срез — редакция 3 протокола и редакция 5 плана B3, база `2c6e96a`.
Статус TARGET, NOT RUN: Go/live/PostgreSQL/model и AC/CT не запускались.
Документы Claude и принятые ADR/контракт не менялись Codex.

- `revision1/`: точные исходные текст/план/checks редакции 1, рассмотренные
  Claude в BC-01…07. Это архив байтов; относительные ссылки внутри исходников
  относятся к их прежнему расположению в `handoff/`.
- `review-inputs.json`, `claude-inputs.sha256`: exact входы read-only ревью
  AR и BC, admission-план ред. 2.7, защищённые ADR/контракт и A-14 source.
- `admission-plan-reviewed.diff`: рассмотренные изменения Claude, только ссылки.
- `revision2.patch`: изменения Codex относительно сохранённой редакции 1.
- `revision2/`: exact snapshot пакета ред. 2, положительно перепроверенного
  Claude; включает прежний checks. Red. 3 добавляет только BC-08 и итог ревью.
- `checks.json`: текущие source hashes, UTF-8/links/whitespace и неизменность
  защищённых/владельческих входов. Не является исполнением модели/verifier.

Ответ на BC — [response](../REVIEW-RESPONSE-codex-b3-admission-change-2026-10-15.md).
Встречное ревью AR — [ARV-01…05](../REVIEW-codex-admission-continuity-2026-10-15.md).
Текущий итог — [повторное ревью](../RECHECK-codex-admission-continuity-2026-10-15.md):
BC-01…07 и ARV-01…05 закрыты, BC-08 внесён. Решения владельца не приняты;
B3 не включён. Evidence повторного ревью и ограниченная правка BC-08 находятся
в `../RECHECK-codex-admission-continuity-2026-10-15-evidence/`.
