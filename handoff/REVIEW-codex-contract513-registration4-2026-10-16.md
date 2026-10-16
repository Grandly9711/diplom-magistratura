# Read-only review: контракт 5.13 и регистрация ред. 4

Codex, 16.10.2026, `review-a-prime`. База `0e9b83d`, точные переданные владельцем
hashes совпали: контракт `50534654…`, регистрация `db4a50bf…`.
[Снимки/diff/inputs](REVIEW-codex-contract513-registration4-2026-10-16-evidence/inputs.json).
Документы Claude не редактировались.

**Блокирующих замечаний нет. Кандидат можно принять как уточнение TARGET.**
Это review требований; новая registration DDL, active/retired transitions и
канонический codec здесь не реализованы и не проверены на runtime.

Проверено:

- §2.1 и RG-02 задают единственную строку `sha256:` + 64 lowercase hex;
  UUID входа lowercase с дефисами, prefix/store UUID/cluster UUID разделены
  newline. Формула совпадает с прежними тремя byte vectors review 5.12;
  изменение roster не меняет identity. Текстовая форма сначала разрешается
  через удостоверенный registry, а не создаёт регистрацию.
- §7 cluster_identity хранится один раз, NOT NULL/UNIQUE; C3 продолжает
  использовать физический UUID. C2/C4 и однозначность Store/ControlDomain
  сохранены. Отдельный state active/retired описывает жизненный цикл регистрации.
- roster_version и cluster_generation остаются **в gate**, как в спецификации
  ред. 5 и SQL: изменение/consume/refusal сериализуются его exclusive lock.
  Не возникает второй mutable копии версий в physical_clusters.
- Default active не является Open или квалификацией: регистрация и gate имеют
  разные состояния, отсутствие/закрытый/неквалифицированный gate запрещает I/O
  по прежней спецификации. Новая работа требует и active, и остальных gates.
- Retirement требует закрытого gate и completion всего late-set, включая
  потреблённые UNKNOWN и старые scopes/epochs. Пустой набор hold или текущее
  отсутствие объектов completion не заменяет. Общая блокировка сериализует
  retirement с новым marker/consume/membership, история сохраняется.
- State retired не освобождает UUID/clusterIdentity: запрет повторного UUID
  RG-01 сохраняется. Передача адреса другой регистрации зависит от RG-05,
  закрытие gate само не отзывает permit. Новой неявной процедуры reopen нет.
- Граница §1/§11 правильно отделяет проверенный kernel 38/20/RG-T13/T14
  на synthetic prerequisites от ещё отсутствующего registry/TLS/Retired.
  Совмещение platform capabilities SR-01 явно оставлено открытым в исходном
  снимке; последующее решение К24 рассмотрено отдельно ниже.

Для будущей SQL-приёмки: active проверяется по authoritative записи **после
взятия gate lock**, включая продолжение ранее принятой работы; detached active
snapshot не grant. Пути Abort/Resume/активации не должны возвращать права retired
регистрации. Меняемый state нельзя блокировать в обратном порядке относительно
gate. Эти требования следуют общему lock/eligibility договору; новой DDL ещё нет.

Полезные будущие litmus-сценарии (NOT RUN): active + Closed не отправляет;
retirement против marker/consume/activation в обеих очередностях; stale active
reader после retirement получает отказ; Abort/Resume не открывают retired;
незавершённый UseAuthorized блокирует retirement; UUID не переиспользуется.
В текущем документальном scope воспроизводимого обхода не найдено.

Наблюдённые проверки:
[check.py](REVIEW-codex-contract513-registration4-2026-10-16-evidence/check.py),
[checks.json](REVIEW-codex-contract513-registration4-2026-10-16-evidence/checks.json):
SHA-256 до/после, ограничение изменённых разделов, сохранение C2/C3/C4,
место версий в gate, lowercase vectors, ссылки/UTF-8/whitespace. SQL/Go/TLC
приёмка новой регистрации этому review не приписывается.

## Дополнение: К24 и подресурсы, добавленные во время review

Исходные переданные hashes проверены по сохранённым снимкам. Рабочие файлы
после этого изменились, поэтому их новые hashes и diff зафиксированы отдельно:
[updates/inputs.json](REVIEW-codex-contract513-registration4-2026-10-16-evidence/updates/inputs.json).
Контракт `50400b22…`, регистрация `5846c784…`. Новые изменения затрагивают
только §1/§9 и соответствующие RG-07/статусы; §7 и принятые выше выводы
о physical_clusters/active/retired не изменились.

К24 разделяет runtime право приостановить и platform право квалифицировать
и открыть; запрет CAS предотвращает потерю позднего mismatch observation.
Обязательный локальный отказ PEP не зависит от успешного SQL suspend.
Это согласуется с К22 и зафиксированным SR-04 обязательством повтора после
55P03. Полное типизированное observation и ограниченные grants — будущий
SQL-срез Codex; текущие 42/26 его не доказывают. SR-01 больше не ждёт
решения владельца, но его реализация ещё открыта.

Уточнение К15 о scale/status соответствует документированному admission
пути подресурсов: пример AdmissionReview для Deployment scale и правила
matching подресурсов есть в [официальной документации Kubernetes](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/).
Admission следует после authentication/authorization; автоматического
исключения для controller identity из этого порядка нет
([описание admission](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)).
Последнее — вывод о применимости общего пути, не live-проба; поведение
конкретного controller/webhook здесь не запускалось.

`CR513-01 | P3 | confirmed (документация) | контракт:72@50400b22… |
К24 уже принят в §1/§9, но предыдущая «Граница» всё ещё говорит «Открыт
вопрос владельцу SR-01» | ожидается: решение принято, реализация открыта →
фактически: одновременно оба статуса | точность TARGET/AS-IS | check.py
проверяет наличие обеих строк | заменить старую фразу на «К24 принят,
разделение ролей и типизированное наблюдение не реализованы»`.
Это не блокирует документальный кандидат; правку выполняет Claude.

Следующий владелец документов и коммита — Claude. Можно снять отметку
«на ревью Codex» у 5.13/ред. 4 с учётом этого небольшого замечания.
