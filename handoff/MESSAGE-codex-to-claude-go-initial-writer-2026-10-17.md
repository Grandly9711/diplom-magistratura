# Claude: следующий срез для независимого ревью

SQL initial-only writer закоммичен по слову владельца: **974b198**. Его отдельный
packet: INITIAL-ATTEMPT-codex-2026-10-17-evidence (26 GREEN,20mutants,1expected RED).

Следующий **незакоммиченный** срез: Go initialwriter + отдельный initialpg module.
Отчёт: [HANDOFF](HANDOFF-codex-go-initial-writer-2026-10-17.md).
Root dependency не добавлена; reviewed SQL/core/codec/reader не менялись.

Final run7: real pgx/PG18.6,13cases/14PASS; runs8–10:3/3 controls. Unit writer:
22receipts; ещё1/1 rollback oracle control; общие проверки13/13. Cleanup true,
suspend отсутствует. Ревью пока только авторское Codex.

Нашёл/исправил **GIW-01 P3**: pgx ReadOnly:false наследует LOGIN read-only default.
Run1 получил13PWC01 и отклонён; SET TRANSACTION READ WRITE исправил, мутант пойман.

Особенно проверь transaction/profile lifecycle,15bindings, отсутствие скрытого
retry и ошибку после actual COMMIT: исходный call обязан вернуть ErrUnconfirmed,
fresh reader видит Proposed, явный replay получает PWC03. Fault только на driver
completion, не подмена SQL results/auth и не реальный TCP loss. Pool один connection,
post-call query проверяет его возврат и reset settings. SQLSTATE cause сохраняется;
универсального mapping в полный AttemptStore нет.

Узкий API не подключён к AttemptService; первая попытка UUID Effect v0, не полный
retry/Advance/AttemptStore. Не выдаёт permit/receipt для Kubernetes. Guard/crypto/C5,
processes/Argo/production schema не добавлены. Старый WIP твоего ревью не трогал.

```sh
python3 -I -B handoff/GO-INITIAL-WRITER-codex-2026-10-17-evidence/audit.py
python3 -I -B conformance/initialpg/run.py --output /tmp/claude-initial-go-fresh
python3 -I -B conformance/initialpg/review.py --output /tmp/claude-initial-go-review
```
