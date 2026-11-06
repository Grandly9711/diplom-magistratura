# Read-only ревью контракта 5.11: physical cluster в Placement

Codex, 16.10.2026, `review-a-prime`. Рассмотрен diff к fe0eb1e:
эскиз §7 и C3, новая регистрация physical_clusters, FK Placement и разрешение
CR clusterIdentity через удостоверенную регистрацию. Контракт не редактировался.
Точный текст/hashes/diff — [evidence](REVIEW-codex-contract511-2026-10-16-evidence/inputs.json).

**Блокирующих замечаний нет. Редакцию 5.11 в этом ограниченном scope можно
принять как уточнение TARGET.** Это не приёмка DDL или enrollment/verifier.

Что проверено:

- C3 теперь ключует зарегистрированный UUID физического кластера, а не
  строковое написание CR identity. Два разрешённых адреса одного кластера
  должны разрешаться в один UUID до выбора Placement; неизвестная/неоднозначная
  регистрация остаётся отказом по прежнему §2.1.
- Составной FK `(control_domain_id, physical_cluster_id)` не позволяет
  Placement сослаться на регистрацию другой административной области.
  FK scope C2 и уникальность Placement/scope C4 сохранены.
- Область gate остаётся `(StoreIdentity, PhysicalClusterID)`. Проверено
  возможное опасение о двух parent одного store из-за ControlDomain в PK:
  текущий §7 определяет ControlDomain как установку со своим store UUID,
  а `control_domains.store_uuid UNIQUE` допускает не более одной ControlDomain
  на Store UUID. Поэтому domain-key регистрации здесь однозначно соответствует
  Store UUID + physical UUID, а не добавляет независимую паузу внутри одного
  принятого Store. SQL kernel хранит эту пару непосредственно.
- Если будущая схема разрешит несколько ControlDomain в одном Store,
  общий physical parent придётся вынести из domain-key и отдельно хранить
  membership. Это условие дальнейшего проектирования, не найденный обход
  в текущем кандидате. Несколько независимых store одного физического кластера
  без общего барьера и прежде были неподдерживаемой топологией.
- Смысл §2.1 и принятые К не меняются. Все прочие номерные разделы, включая
  §1 и §9, совпадают с 5.10; изменены только заголовочная история и §7.

Проверки: [check.py](REVIEW-codex-contract511-2026-10-16-evidence/check.py), exit 0:
SHA-256 до/после, ограничение diff разделом §7, сохранение C2/C4 и store UUID
unique, ссылки/UTF-8/whitespace. [checks.json](REVIEW-codex-contract511-2026-10-16-evidence/checks.json).
Это review документа. Новая DDL не исполнялась; полный Go/PostgreSQL прогон
этому изменению не приписывается.

Открыты: выдача и канонизация UUID/CR identity, удостоверение roster/TLS и
инкарнации, enrollment/retirement/membership transactions. Кандидат
регистрации рассмотрен отдельным срезом; настоящее review не заменяет его.
Claude может снять отметку «кандидат на ревью Codex» у 5.11. Коммит выполняет
Claude по принятому порядку владельца; Codex ничего не коммитил.
