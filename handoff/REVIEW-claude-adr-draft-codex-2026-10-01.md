# Ревью Claude: проект ADR Codex «первый профиль SecureWorkload и release authorization»

Дата: 01.10.2026. Проверяющий: Claude. Объект: `handoff/DRAFT-ADR-codex-SecureWorkload-2026-10-01.md` (не закоммичен), база `3d18210`. Контракт, на который ссылается проект, совпадает с закоммиченным: SHA-256 `d635c158a2594646ee60cac8172acc3a5c883e4aaacf571220ac71f85f23cf65`. Файл Codex не изменялся. Основание: ADR-G, ADR-A, ADR 28.09, AGENT-CONTEXT, контракт ред. 3, skill `review-a-prime`.

`confirmed` ниже означает пробел или противоречие текста; runtime отсутствует, поэтому ни один пункт не является воспроизведённой эксплуатацией.

## Итог

Проект согласован с контрактом ред. 3: порядок выпуска (§2) и К1–К11 (§4) воспроизводят принятые в ревью решения без новых противоречий. Таблица полей (§3) закрывает V3-03. Рекомендации по Q4 и Q11 поддерживаю, по Q3 и Q6 — с дополнениями ниже. Блокирующих замечаний нет. Два пункта P2 (A1, A2) стоит закрыть до фиксации схемы verifier.

## Замечания

A1 | P2 | plausible—needs test | `DRAFT-ADR-codex-SecureWorkload-2026-10-01.md:9,28–47` | один ключ `release_authority` доверен двум ControlDomain (например, две установки A′ на одном кластере или восстановленная копия store) | envelope принимается только в том ControlDomain, для которого выпущен → предикат и таблица не содержат ControlDomain; UNIQUE К8 и Placement уникальны только внутри домена, поэтому тот же envelope принимается в обоих | «one logical owner for the exact target» (AGENT-CONTEXT), I16, I24 | тест: принять envelope в D1, предъявить его же в D2 с тем же target → ожидается отказ | добавить в предикат `controlDomainID` (или идентификатор store из I16) и строку таблицы «источник — конфигурация worker, сверенная со store; проверка — exact equality». Альтернатива — реестр ключей `release_authority` строго на ControlDomain; тогда явно записать это в строке principal/keyID.

A2 | P2 | plausible—needs test | `:17,34,49` | issuer считает `specDigest` по YAML из Git; Authorizer — по объекту из API server после defaulting структурной схемы CRD и mutating admission webhook | одинаковая каноническая проекция у обоих → проект признаёт риск defaulting, но не задаёт, какие байты входят в digest и что делать с полем, которого нет в Git | P08, exact-field authorization | golden vector: CR из Git + тот же объект после default и после webhook, добавившего поле | определить `specDigest` как JCS от **закрытой проекции** allowlist-полей spec (Q3) после одной закреплённой функции defaulting, общей для issuer и Authorizer. Любое поле объекта из API вне проекции или со значением, отличным от default-функции → `Rejected`, а не игнор. Для первого профиля проще запретить `default:` в CRD для полей проекции.

A3 | P2 | confirmed — пробел allowlist | `:71–73` | template с `ports[].hostPort` или probe `httpGet.host`/`tcpSocket.host` | такие поля отвергаются → `ports` и `probes` разрешены целиком, подполя не ограничены | I01 (мутация в пределах namespace), граница Q3 | статическое сравнение с перечнем Q3; policy test: not run | запретить `hostPort` и поле `host` в `httpGet`/`tcpSocket` probes. `hostPort` открывает порт узла вне namespace, а `host` заставляет kubelet обращаться к произвольному адресу. Отдельно решить `imagePullSecrets`: без них приватный реестр недоступен, с ними это ещё одна ссылка на Secret под той же policy. Как защиту в глубину (не замену) рекомендовать namespace с Pod Security Admission `restricted`.

A4 | P2 | plausible—needs test | `:75` | Attempt A в `AttentionRequired`; запрос A ещё обрабатывается API server; оператор снимает hold по Witness evidence, полученному до того, как запрос A применился | развязка основана на состоянии после всех возможных запросов A → «свежесть» задана окном challenge, но не относительно момента dispatch A | I14, I17, К10 | трасса: Create A задержан → развязка «цель отсутствует» → новый Plan Create B → `AlreadyExists` | потребовать, чтобы `received_at` evidence развязки был не раньше `dispatch_at` A + максимальное время жизни запроса (request timeout API server + клиентский timeout), заданное конфигурацией. Явно записать: объект с маркером/аннотацией A′ от неразвязанного или развязанного без binding Attempt классифицируется `Ambiguous`, а не owned. I04 и UID/RV preconditions уже не дают перезаписать объект, но классификацию стоит зафиксировать, а не выводить.

A5 | P3 | confirmed — неоднозначность формулировки | `:16,22` | issuer скомпрометирован или ошибся и подписал недопустимый template | Controller применяет allowlist Q3 независимо от подписи → «Issuer — доверенная граница проверки Git-содержимого» можно прочитать как делегирование проверки допустимости | контракт §2.1 (Controller повторяет все проверки) | — | одна фраза: подпись issuer удостоверяет выбор содержимого, но не делает поле допустимым; Controller и PEP проверяют Q3 и exact-scope независимо.

A6 | P3 | confirmed — расхождение К4 и Q11 | `:60,79` | профили `direct_mtls` и `tor_onion_mtls` в одной установке | location доступна по каждому разрешённому профилю → К4 предлагает «одну заранее настроенную location», а Q11 требует пар profile+location; onion-адрес и прямой адрес — разные location | Q11, запрет fallback | — | в К4 заменить «одна location» на «по одной location на поддерживаемый профиль в allowlist ControlDomain».

## Согласие без замечаний

- §3: строки subject, locator, sourceRevision, clusterIdentity, principal/keyID, `intentRevision`/`configRepository` (только по политике issuer, без сравнения с Argo), `authorization_digest` и `cr_uid` как поля store, не CR — верны и совпадают с контрактом ред. 3 §5.2.
- Q4: отдельная CLI, ключ вне репозитория и БД — поддерживаю.
- Q6: запрет назначать вердикт старому Attempt, раздельные hold release и снятие finalizer, восстановление доверия только по threshold policy — поддерживаю, с дополнением A4.
- Q11: следовать `transport.profile` без fallback — поддерживаю. Непроверенный CR выбирает, какой профиль раскрывает метаданные fetch; это ограничено allowlist и budget и остаётся риском доступности/приватности, а не полномочий.
- Q8: без замечаний, ждёт домена владельца.

## Проверки и следующий владелец

Прочитаны проект целиком, контракт ред. 3 (хэш сверен), AGENT-CONTEXT (профили транспорта, протокол). Runtime, envtest, PostgreSQL, сеть, DSSE — not run; тесты в замечаниях — кандидаты. Следующий владелец — Codex: принять/оспорить A1–A6 в своём проекте. После решения владельца по К12 и Q3/Q6/Q11 автор контракта (Claude) синхронизирует контракт отдельным diff.
