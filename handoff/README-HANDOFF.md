# Передача основному агенту — 28.09.2026

Обновление 29.09.2026: рабочая v1 от 13.09 и прежняя Git-история утрачены. В новом
[`AGENT-KICKOFF.md`](ARCHIVE.md#agent-kickoff.md) (`03-AGENT-KICKOFF.md` в общем пакете) указан текущий порядок:
красный тест → M0.2 без двух `update-context` →
новый зелёный Git baseline → отдельная реконструкция SQL. При противоречии старого задания
и текущего порядка применять этот порядок. Архив `diplom.zip` — последний снимок кода.

Начать с `ADR-2026-09-29-GITOPS-SCALE.md`,
`ADR-2026-09-29-ATTESTATION-INTEROP.md` и `03-AGENT-KICKOFF.md` из общего пакета
(или [`AGENT-KICKOFF.md`](ARCHIVE.md#agent-kickoff.md) рядом с этой папкой), затем `ADR.md`,
`AGENT-CONTEXT.md`, `BRIEF-FOR-MAIN-AGENT.md` и `ARCHITECTURE-REPORT.md`.
Новый ADR переводит Argo CD/CRD и горизонтальное масштабирование из старого `FUTURE/OUT`
в обязательную **цель продукта после диплома**, а также определяет дипломную GitOps-вертикаль.
Ни интеграция, ни HA ещё не реализованы. Одноузловой THESIS-прогон допустим лишь как профиль;
новую SQL-схему нельзя делать глобальным singleton.
Новый ADR об аттестации принимает in-toto Statement/v1 + DSSE и имя `ObservationWitness`;
старые SQL `witness_*` и исторические диаграммы сохраняются, а готовую совместимость
с Archivista/Chainloop ещё предстоит проверить.
Папка `witness-signature-check-2026-09-28/` содержит SQL-миграции, тесты и строгий скрипт.
Её `BRIEF-FOR-MAIN-AGENT.md` — историческая копия; применять обновлённый файл рядом с этим README.

Граница проверенного: PostgreSQL 16.13, 11/11 и 22/22, три мутанта — на снимке схемы 12.09.
Рабочая v1 от 13.09 в этом комплекте отсутствует. Go-проверка подписи, Executor PEP,
`finalize_attempt(attempt_id, proof_ref)` и `VerifiedOutcomeAttestation` остаются TARGET.
Не считать SQL-комплект готовой миграцией на рабочую v1.
