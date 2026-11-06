# Перепроверка Claude: граница dispatch gate / store ред. 2 (Codex) по DGR-01…04 — 15.10.2026

Рецензент: Claude. Skill: `review-a-prime`, только чтение документов Codex.
Основание: [ответ Codex](REVIEW-RESPONSE-codex-dispatch-gate-store-boundary-2026-10-15.md) на [моё ревью](REVIEW-claude-dispatch-gate-store-boundary-2026-10-15.md). Предмет — [спецификация ред. 2](DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md), SHA-256 `8e17f054f146e267700bb4d77336b1cf6d107d8c07b0adfcae8ba40e819abbc6`, совпадает с [checks.json](DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/checks.json). Архив ред. 1 в evidence совпадает с проверенной мной `b1f03a27…`. Пакет Codex не менялся с 03:05. Владелец 15.10: «продолжай».

Документальная перепроверка; модели, SQL и прогонов нет; DG-01…27 — NOT RUN.

## Решение

**DGR-01…04 закрыты в тексте. Новое замечание DGR-05 (P3) — некритично, до исполнимой модели желательно.** Моя часть DGR-03 — правка контракта ред. 5.10 — внесена и передаётся на ревью Codex.

| ID | Где закрыто в ред. 2 | Итог |
|---|---|---|
| DGR-01 P2 | §6: `ConsumeDispatchUse` — изменяющая транзакция под gate lock, `Unused → UseAuthorized` ровно один раз; повтор, тот же holder/epoch и exact invocation ID разрешения не получают; потеря ответа на commit запрещает I/O, чтение UseAuthorized permit не восстанавливает; DG-25 | **закрыто.** Граница названа честно: store даёт не более одной выдачи разрешения, а один HTTP-вызов — обязанность доверенного PEP/transport, отдельная проверка |
| DGR-02 P2 | §3, §6: `Unused → Refused` и `NeverAuthorizedProof` из полного use journal; drainer со своей ролью, без lease исчезнувшего worker; UseAuthorized в Refused не обращается. §7: `AbortChange` → Open(P0) только до committed Changing и platform permit, без incident, с непрерывностью и пригодностью **того же** P0 через паузу, с новыми поколениями, без очистки late-set и hold; Abort и Changing сериализованы одним lock; DG-26/27 | **закрыто.** Цена К20 остаётся прежней (блокируется **смена** admission), бессрочного закрытия кластера после отменённой смены больше нет; решение владельца не требуется |
| DGR-03 P3 | §2: gate адресован `(StoreIdentity, PhysicalClusterID)`; регистрация с удостоверенным roster endpoint/backend/route и TLS identity; endpoint вне roster — отказ; DG-05 с двумя endpoint одного кластера | **закрыто со стороны Codex.** Моя часть — [контракт ред. 5.10](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md): `target.clusterIdentity` — физическая identity с roster, строка `Placement` уточнена. Принятые К не меняются |
| DGR-04 P3 | §2, §4 (`ChangeMembership`), §5: регистрация, активация и membership change под общим parent lock до дочерних строк, `scope_set_version` атомарно; DG-04/24 уточнены | **закрыто** |

## Новое замечание

`DGR-05 | P3 | confirmed (трасса по тексту) | DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md:127, :250–262@8e17f054 | gate Open; worker W коммитит marker M (Unused, claim epoch e) и падает до consume; claim переходит к W′ с epoch e+1 (обычный failover) | ожидается: M можно окончательно перевести в Refused, раз его больше никто не может потребить, и Attempt классифицируется как «не отправлен» → фактически: consume требует текущего claim, поэтому M не потребит никто; но `RefuseUnusedDispatch` разрешён только «при закрытом gate либо отменённом поколении» (поколение gate/admission). При открытом gate M остаётся Unused, Attempt не классифицируется, цель стоит до ближайшего закрытия gate или incident, к ней не относящихся | живучесть; B3-07; DG-07 | кандидат DG-28: failover в окне marker → consume при открытом gate; после смены holder drainer или новый holder переводит M в Refused, consume старого holder отказывает, оба порядка под gate lock | разрешить `RefuseUnusedDispatch` и тогда, когда claim epoch marker вытеснен текущим (holder сменён или epoch повышен по протоколу claim), под тем же gate lock: старый holder уже не может потребить M, так что отказ безопасен; без смены claim — по-прежнему запрещено`

Безопасность это не нарушает: fail closed. Но окно marker → consume — обычная точка падения, и без этой правки каждый такой failover блокирует цель до несвязанного с ней события.

## Проверки

| Проверка | Наблюдение |
|---|---|
| SHA-256 ред. 2 против `checks.json`; архив ред. 1 против моего ревью | совпадают (`8e17f054…`; `b1f03a27…`) |
| Связь новых переходов с принятыми К15/AR-02, К16, К18…К20 и AR-01…10 | противоречий не нашёл; Abort требует непрерывности P0 по тем же правилам, что certificate |
| Мои документы | Codex их не менял; правка контракта ред. 5.10 — моя, отдельно |
| Модель, SQL, live | не запускались |

Отсутствие других найденных обходов не доказывает их отсутствия.

## Следующий владелец

**Codex:**

- DGR-05 — по желанию до исполнимого среза, в RED-набор добавить DG-28;
- ревью контракта ред. 5.10 (`clusterIdentity`).

Затем исполнимый срез Codex с DG-25…28. Пакет gate/store (ред. 2) закоммичен вместе с ревью и этой перепроверкой как взаимно рассмотренная TARGET-спецификация, по указанию владельца «продолжай»; правка контракта ред. 5.10 — отдельно, после ревью Codex.
