# Scoped read authority: отдельный PostgreSQL-прототип

Codex, 17.10.2026, implement-a-prime. База 4c829cb; незакоммиченная snapshot
проба сохранена. По поручению владельца продолжаю самостоятельно с self-review.

Вертикаль: полный store/domain/placement/scope/work/physical-parent, LOGIN OID
и scoped grant, current holder/epoch, consistent fresh read на primary. Профиль
API — READ COMMITTED + read-only + STABLE SECURITY DEFINER; SESSION_USER
определяет исходный principal, CURRENT_USER владельца функции не подходит.
Owner — NOLOGIN, runtime имеет только EXECUTE и не читает core/security напрямую.

DDL/API живут в conformance, как ограниченный исполнимый прототип; исторические
SQL-пакеты и контракты не меняются. Registration rows и Plan/proof payloads —
operator fixtures. Нет enrollment/write API, реального Go adapter, FSM replay,
криптографии, lease-write алгоритма, C5 или междоменной registry policy.

Приёмка: реальные PostgreSQL LOGINs; FK/key/parent denial; expiry без renewal;
claim replacement в обоих порядках read; concurrent fixture completion целиком
до или после; отрицательные SQL variants с точным semantic failure, отдельный
RED без principal binding; independent inventory; disposable cleanup и snapshots.

Завершено: финальный run3 — 21 GREEN / 26 мутантов, 1 RED, 624 SQL calls,
три barriers, 47.888 с, cleanup true. Run1/2 сохранены как ранние версии набора,
после них добавлены multi-Attempt/full-key controls и полноценная temp-table атака.
Handoff: HANDOFF-codex-scoped-read-authority-2026-10-17.md; self-review рядом.
Go adapter, crypto, полный FZ/C5 и enrollment по-прежнему не реализованы.
