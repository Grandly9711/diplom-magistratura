# WIP Codex: TLA+ регистрационные поколения gate

Завершён: [handoff](HANDOFF-codex-dispatch-gate-registration-tla-2026-10-16.md),
8/8 baseline, 23/23 mutants, 10/10 witnesses, 4/4 order controls; audit exit 0.
Формальный срез передан на независимое review, файлы заморожены.

16.10.2026, база `589ee91`. Продолжение принятого владельцем К22/К23 после
сдачи SQL 38/20 Claude на независимое review. Skill: `implement-a-prime`.

Scope: только `formal/dispatchgate/` и новые собственные handoff/evidence.
SQL, его runner и документы сданного review не редактируются; исходные hashes
зафиксированы в `DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/inputs.json`.

Цель: конечная safety-модель roster_version/cluster incarnation, соответствующая
DG-29/RG-T13 и DG-30/RG-T14. Подготовка/marker/consume/certificate связываются
с версиями. Смена roster инвалидирует Unused, но не отзывает permit. Объявление
инкарнации закрывает gate, требует квалификации/recheck; Unused → Refused,
UseAuthorized сохраняется с UNKNOWN на классификацию. Runtime/новая
квалификация, криптография и detector completeness не добавляются.

Приёмка: прежние пять конфигураций с новыми переходами, отключёнными конечными
константами; отдельные registration и isolation конфигурации; named semantic
mutants RED до baseline GREEN; отдельные свидетели поздней отправки и смешанных
use states. Parse/setup/timeout не считаются контрпримером. Source hashes и
точные effective TLA/config/логи сохраняются. Коммит делает Claude после review.
