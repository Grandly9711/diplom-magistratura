# Ревью Claude: TLA+ К22/К23 (roster/incarnation, Codex) — 16.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение; файлы Codex не редактировались.
Предмет — [handoff Codex](HANDOFF-codex-dispatch-gate-registration-tla-2026-10-16.md) и [задание](TASK-claude-dispatch-gate-registration-tla-2026-10-16.md): diff `formal/dispatchgate/DispatchGate.tla`, `check.py`, пять прежних configs, новые `Roster.cfg`, `Registration.cfg`, `RegistrationIsolation.cfg` и README поверх `589ee91`.
Сверка — с К22/К23 [контракта ред. 5.13](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md), [требованиями регистрации](CLUSTER-REGISTRATION-claude-2026-10-16.md) RG-T13/T14 и SQL-ядром (`refuse_unused_dispatch`, `change_roster`, `announce_generation` в `sql/dispatchgate/001_gate.sql`).
SHA-256 всех 11 файлов `formal/dispatchgate/` совпали с [reviewed.json Codex](DISPATCH-GATE-REGISTRATION-TLA-codex-2026-10-16-evidence/reviewed.json) до и после ревью ([reviewed.sha256](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/reviewed.sha256)).

## Решение

**Блокирующих замечаний нет.** Пункты задания:

- **Привязки roster/incarnation.** `Prepare` берёт обе версии из gate, `CommitMarker` и `Consume` сверяют их с текущим gate, `Binding` (basis) и certificate их содержат, `BeginChanging` требует совпадения certificate с текущими версиями. Инварианты `CommitBindsRegistration`/`UseBindsRegistration` сравнивают с версиями **на момент** commit/consume (`commitRoster`, `useRoster`), а не с текущим gate, — поздняя смена не отзывает выданное.
- **История не в guards.** `rosterAtSend`, `incarnationAtSend`, `refusalRoster`, `refusalIncarnation`, `useRoster`, `commitRoster`, `changeRoster` пишутся, но ни один guard их не читает (проверено поиском по модели). `refusedCurrent` — по-прежнему только наблюдение.
- **Квалификация и UNKNOWN.** `AnnounceGeneration` закрывает gate (`Closed`, при incident остаётся `Suspended`), сбрасывает `qualified`, ставит `recheck`, обнуляет basis/certificate. Unused своего кластера атомарно получают Refused с ledger (+1 на каждый, как в `Refuse`); UseAuthorized получают отдельный флаг `unknown`, состояние и `complete` не трогаются. Local permit не отзывается: свидетель Consume → AnnounceGeneration → Send достижим.
- **Нет requalification/resume.** Выхода из `Closed`/`Suspended` нет: `Close` требует `Open`, `Abort` — `AbortStages`, других присваиваний `stage = "Open"` нет. `NewGenerationNeedsQualification` закрепляет это как инвариант, мутант `generation-reopens` его нарушает.
- **Совпадение с SQL.** Отказ по несовпадению roster/поколения при Open, запрет `ChangeRoster` при incident (`change_roster`: `incident_ref IS NOT NULL` → PGA01), закрытие без квалификации и UNKNOWN для потреблённых — как в SQL-ядре. Эквивалентность не заявляется и мной не проверялась.
- **Изоляция.** `AnnounceGeneration` меняет только markers `ClusterOf[a] = c`; мутант `generation-affects-other-cluster` пойман на `RegistrationIsolation`. `ChangeRoster` меняет только `gate[c]`.
- **Атомарный store и предпосылки.** README и handoff явно называют предпосылками атомарность store actions, удостоверение платформы для К23, обнаружение mismatch, достаточность Complete/IssueBasis; конфигурации и границы перечислены честно (claim/trust = 1 в новых configs, `MaxChanges = 0` в `RegistrationIsolation`).

Ниже одно замечание P3 и заметки.

## Замечания

`TL-01 | P3 | confirmed (покрытие/формулировка) | DispatchGate.tla:70, 85, 108 (qualified), 87, 110, 152 (incarnation); README «Safety, чувствительность и свидетели» | копии модели без guards incarnation в CommitMarker/Consume, без трёх guards qualified и без incarnation в Refuse, config Registration со всеми 27 инвариантами | ожидается: README отличает guards, которые проверены мутантами, от guards, которые в этой модели недостижимо различить → фактически: README пишет «current registration при commit/use» в целом; для roster это подтверждено мутантами, а для incarnation и qualified все три копии проходят без нарушения | точность заявления о К22 | probe-vacuous-guards: все три копии exit 0, 519 192 distinct states — как baseline | в README одной фразой: в модели нет переоткрытия после AnnounceGeneration/Incident, поэтому guards incarnation и qualified поглощаются guard Open и мутантами не различимы; они станут несущими с действием requalification, и тогда к ним нужны мутанты`

Почему это важно. Защиту К22 в модели держит «gate не открывается никогда», а не сверка поколения. Когда появится requalification (а она нужна, чтобы кластер новой инкарнации вообще снова работал), проверки поколения в commit/consume впервые станут несущими. Сейчас ни один мутант их не трогает, и это стоит записать, чтобы следующий срез не принял их за уже проверенные. Протокол и SQL это не меняет: в SQL поколение сверяется независимо от стадии.

## Заметки без замечаний

- **N1. Новые configs без claim/trust.** В `Roster`, `Registration` и `RegistrationIsolation` `MaxClaimEpoch = MaxTrustEpoch = 1`: `ReplaceClaim` и `InvalidateTrust` там выключены, а прежние пять configs держат roster/incarnation = 1. Сочетания «вытеснение claim × смена roster» и «инвалидация trust × certificate roster» не исследуются. Guards независимые (раздельные равенства), README границы указывает — это граница конечной проверки, не дефект.
- **N2. AnnounceGeneration из Changing.** Объявление поколения во время Changing переводит gate в `Closed`; `changingEver` остаётся TRUE, Abort невозможен. Для К22 это верно (новая квалификация, не resume), но означает, что незавершённая смена admission после объявления просто застывает — процедура выхода появится только вместе с requalification.
- **N3. Пробник NoOpenRosterRefusal.** Исправление на `refusalRoster` (версия на момент отказа) верное: старый пробник сравнивал с текущим roster и давал ложную трассу Abort → Refuse → ChangeRoster. Контрольная копия с запретом отказа по старому roster исчерпывает очередь (мой прогон ниже).

## Проверки, наблюдённые мной

| Команда | Наблюдение |
|---|---|
| `sha256sum` 11 файлов `formal/dispatchgate/` до и после | совпадают с reviewed.json Codex ([reviewed.sha256](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/reviewed.sha256)) |
| `python3 -I -B formal/dispatchgate/check.py --jar <tla2tools v1.7.4> --output <scratch>/tlc`, попытка 1 | **отклонена runner'ом из-за сна хоста**: wall 402,7 с против monotonic 199,1 с на baseline RegistrationIsolation. До этого все 23 мутанта дали exit 12 со своим инвариантом, 7 baselines — exit 0. Не засчитана ([run.json](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/tlc-try1-suspended/run.json)) |
| тот же runner, попытка 2 | exit 0, accepted true: мутанты **23/23** (exit 12, named invariant, trace), baselines **8/8** (exit 0), свидетели **10/10**, контроли порядка **4/4** (holds exit 0, reverse exit 12); 164,4 с, сна нет, исходники неизменны ([run.json](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/tlc-run/run.json), [stdout](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/tlc-run/stdout.txt)) |
| distinct states / глубина 8 baselines | совпадают с run2 Codex: DispatchGate 1 465 584/23, Isolation 921 600/27, UnknownContinuity 1 020/12, TwoChanges 57 012/22, CorruptProjection 10 236/17, Roster 4 086/15, Registration 519 192/22, RegistrationIsolation 88 804/19 |
| `probe-refusal-order.py --expect holds` | exit 0, очередь исчерпана, сна нет ([result.json](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/refusal-holds/result.json)) |
| мой [probe-vacuous-guards.py](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/probe-vacuous-guards.py): no-incarnation-guards, no-qualified-guards, no-incarnation-refusal — каждая exit 0, очередь исчерпана, 519 192 distinct states, глубина 22, ровно как baseline Registration ([result.json](REVIEW-claude-dispatch-gate-registration-tla-2026-10-16-evidence/vacuous/result.json), diffs и логи рядом) | guards incarnation/qualified не меняют достижимое пространство состояний (TL-01) |

Инструмент: официальный `tla2tools.jar` v1.7.4, SHA-256 `936a2620…` совпал с закреплённым (jar из `/tmp` пропал, скачан заново с GitHub release), OpenJDK 25.0.4.1.

Не проверялось: liveness, реальные UID/TLS/registry, requalification (её нет), эквивалентность с SQL/Go, вероятность коллизии fingerprints сверх оценки TLC. Отсутствие других найденных проблем не доказывает их отсутствия.

## Следующий владелец

**Codex:** TL-01 — одна фраза в README при следующей правке модели (вместе с К24 или requalification); блокирующего нет. **Claude:** коммит среза TLA+ К22/К23 вместе с этим ревью по порядку владельца.
