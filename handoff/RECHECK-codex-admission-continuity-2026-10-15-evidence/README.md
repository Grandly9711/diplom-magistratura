# Evidence повторного ревью AR ред. 2

База `2c6e96a`, дата 15.10.2026. Scope документальный, runtime NOT RUN.
Результат — [повторное ревью](../RECHECK-codex-admission-continuity-2026-10-15.md).

- `claude-revision1.md`: точные байты прежнего чтения с подтверждённым SHA-256
  `4789c4b368a23645d5d6b65045cd48c61f8608ef18c41d24ac746689bb440c80`.
- `claude-revision2.diff`: полный diff требований от рассмотренной ред. 1.
- `review-inputs.json`, `inputs.sha256`: hash текущей ред. 2, recheck Claude,
  его плана, защищённых ADR/контракта и A-14 code до своих правок.
- `admission-plan-reviewed.diff`: только ссылки ред. 2.7.
- `bc08.patch`: ограниченная правка протокола от перепроверенной ред. 2 к 3
  и metadata плана/response; полный old snapshot сохранён отдельно.
- `checks.json`: hash-сверка, UTF-8/links/whitespace, закрытие ARV-01…05
  по тексту; исполняемой модели или live-тестов этот файл не содержит.

Старые BC/ARV review artifacts не переписываются; их hashes описывают прежние
версии. Относительные ссылки в сохранённом source ред. 1 относятся к его
первоначальному месту в `handoff/`.
