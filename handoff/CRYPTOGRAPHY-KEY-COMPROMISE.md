# Криптографическая модель и компрометация закрытого ключа

Статус: TARGET-A′ security extension. Документ относится прежде всего к ключу подписи
OCI-артефактов. Ключи mTLS для PostgreSQL и Kubernetes имеют отдельные, более короткие
credential lifecycles, но используют тот же принцип немедленного отзыва и ротации.

## 1. Непреодолимое ограничение

Если злоумышленник получил закрытый ключ подписанта, корректная подпись больше не доказывает,
кто именно её создал. Криптографический алгоритм не способен отличить владельца ключа от
злоумышленника, использующего точную копию этого ключа.

Следовательно, решение не может сводиться к повторной проверке той же подписи. Необходимы:

- отзыв доверия к ключу;
- ограничение временного окна;
- независимые доказательства identity/provenance;
- инвентаризация всех артефактов, связанных с ключом;
- повторная авторизация уже развёрнутых digest;
- выпуск нового ключа или переход на краткоживущие ключи.

Намеренная передача private key третьему лицу считается не менее серьёзной, чем кража: событие
сразу получает статус `confirmed`, а начало compromise window берётся не позже первого момента,
когда получатель мог скопировать ключ. «Забрать ключ обратно» недостаточно — цифровую копию нельзя
считать уничтоженной, поэтому прежняя key generation больше не возвращается в `active`.

NIST относит к compromise recovery обнаружение и уведомление, отзыв, выпуск replacement key,
учёт затронутой информации и аудит действий:
[NIST SP 800-57 Part 2 Rev. 1](https://csrc.nist.gov/pubs/sp/800/57/pt2/r1/final).

## 2. Рекомендуемая базовая модель подписания

Для thesis scope предпочтительна identity-based/keyless подпись Sigstore:

1. CI получает краткоживущую workload identity через OIDC.
2. Cosign создаёт ephemeral key pair в памяти.
3. Fulcio связывает public key с identity коротким сертификатом.
4. Подпись, сертификат и proof of inclusion фиксируются в Rekor.
5. Pipeline-tool проверяет digest, issuer, subject/workflow identity, certificate validity,
   transparency proof и локальную trust policy.

Закрытый ephemeral key не сохраняется в PostgreSQL, Kubernetes Secret или файловой системе.
Sigstore прямо описывает краткоживущие сертификаты, ephemeral keys и append-only transparency
log как уменьшение проблемы долгоживущих ключей:
[Sigstore security model](https://docs.sigstore.dev/about/security/),
[Sigstore keyless overview](https://docs.sigstore.dev/cosign/signing/overview/).

Keyless не устраняет компрометацию CI/OIDC identity. Он уменьшает время и область действия
украденного ключевого материала, а transparency log делает подозрительное подписание
обнаруживаемым. Поэтому monitoring log является обязательной частью модели.

Если keyless недоступен, допустим KMS/HSM-backed key, для которого:

- private key является non-exportable;
- CI получает только право `sign`, а не чтение ключа;
- signing permission краткоживущее и связано с workload identity;
- root key trust policy хранится offline;
- высокорисковый release требует независимого threshold approval, например 2-of-3.

Разделение ролей и threshold signatures уменьшают последствия компрометации одного ключа; этот
принцип лежит в основе TUF:
[Survivable Key Compromise in Software Update Systems](https://theupdateframework.io/papers/survivable-key-compromise-ccs2010.pdf).

## 3. Что должна проверять ArtifactAuthorization

Строковое поле `signatureRef` из диаграммы №03 недостаточно. Результат проверки должен быть
неизменяемым `ArtifactAuthorization` со следующими привязками:

| Поле | Смысл |
|---|---|
| `artifact_digest` | Точный OCI manifest digest |
| `signature_bundle_digest` | Digest полного verification bundle |
| `signer_identity` | Ожидаемый CI/workload identity, не произвольная строка |
| `issuer` | Разрешённый OIDC issuer или PKI CA |
| `key_id/certificate_fingerprint` | Идентификатор использованного verification material |
| `signed_at/integrated_time` | Проверенное время подписи/включения в log |
| `transparency_log_entry` | Ссылка и digest inclusion proof |
| `trust_policy_id + version` | Точная версия правил авторизации |
| `trust_epoch` | Глобальная версия состояния доверия |
| `verdict` | allow, deny, quarantined или indeterminate |
| `evidence_id` | Неизменяемое evidence проверки |
| `valid_until` | Ограничение срока использования решения |

Cosign связывает signature payload с digest образа и позволяет проверять certificate identity и
issuer: [Sigstore verification](https://docs.sigstore.dev/cosign/verifying/verify/).

## 4. Trust epoch

Каждое изменение ключевого доверия увеличивает монотонный `trust_epoch`:

- добавление/удаление signer identity;
- suspected или confirmed compromise;
- отзыв сертификата/ключа;
- изменение threshold;
- замена root/intermediate material;
- изменение правила допустимого signing time.

`ArtifactAuthorization`, `ActionPlan`, `GuardDecision` и `AuthorizedCommand` фиксируют epoch,
при котором были созданы. Executor PEP непосредственно перед network dispatch сравнивает epoch
команды с текущим epoch PostgreSQL. Несовпадение означает отказ до внешнего effect и новое
планирование.

Это закрывает race: ключ мог быть отозван после решения Guard, но до запроса в Kubernetes.
Проверка trust epoch не делает внешний effect exactly-once и не заменяет reconciliation.

## 5. Протокол при подозрении или подтверждении компрометации

### Фаза A — containment

1. Записать append-only `KeyCompromiseEvent` с `suspected_at`, `detected_at`, source evidence и
   неопределённой нижней границей compromise window.
2. Перевести key/identity в `suspected` или `revoked`.
3. Атомарно увеличить `trust_epoch` и опубликовать новую immutable trust-policy version.
4. Немедленно запретить новые deployment, если authorization зависит только от этого ключа.
5. Инвалидировать ещё не отправленные AuthorizedCommand старого epoch.
6. Остановить signing permission в CI/KMS/OIDC и отозвать активные credentials.

Для fail-closed containment допускается один специально уполномоченный incident-responder.
Возврат ключа или identity в состояние `trusted` должен требовать независимого одобрения,
например 2-of-3, чтобы злоумышленник не смог восстановить доверие тем же скомпрометированным
каналом.

### Фаза B — определение области воздействия

По `key_id`, signer identity и trust-policy version найти:

- все `ArtifactSignatureEvidence`;
- все `ArtifactAuthorization`;
- все принятые intents и plans с соответствующим artifact digest;
- все текущие `ResourceBinding`, развёрнутые по этим authorization;
- все pending и indeterminate attempts.

Если надёжное время начала компрометации неизвестно, все подписи этим ключом считаются
подозрительными. Нельзя автоматически объявлять подписи «до обнаружения» безопасными.

Если имеется проверяемый transparency timestamp и независимо установленная верхняя граница
компрометации, политика может отдельно разрешить историческую подпись, созданную раньше этой
границы. Такое решение должно быть явным, версионированным и аудируемым.

### Фаза C — уже работающие workload

Для каждого затронутого active binding:

1. выполнить read-only revalidation фактического image digest;
2. перевести binding в `quarantined`, пока новый authorization отсутствует;
3. запретить автоматические update/retry для этого artifact digest;
4. если известен ранее одобренный digest с независимым evidence — предложить rollback как новый
   Plan/Effect и снова провести Guard;
5. если known-good digest отсутствует — `attention_required`, без автоматического delete.

Компрометация ключа не должна автоматически удалять workload: удаление может увеличить ущерб и
само является внешним effect. Безопасным автоматическим действием является блокировка новых
мутаций и постановка revalidation/quarantine.

### Фаза D — восстановление доверия

1. Выпустить новую identity/key generation; при long-lived key — в KMS/HSM как non-exportable.
2. Обновить trust policy через независимый root/threshold approval.
3. Повторно собрать или независимо проверить known-good OCI digest.
4. Подписать его новой identity и получить новый transparency evidence.
5. Создать новый `ArtifactAuthorization` с новым trust epoch.
6. Re-plan/redeploy только через обычный Guard-constrained workflow.
7. Закрыть incident только после учёта всех затронутых binding и pending attempts.

## 6. Состояния ключа

| Состояние | Новые deploy | Уже работающие workload |
|---|---|---|
| `active` | Разрешены по policy | Нормальный контроль |
| `suspected` | Fail closed | Revalidation + quarantine |
| `revoked` | Запрещены | Reauthorization обязательна |
| `retired` | Новые подписи запрещены; старые — по исторической policy | Допустимы только с проверенным временем |
| `destroyed` | Запрещены | Метаданные key ID сохраняются для аудита |

## 7. Разные уровни компрометации

| Что скомпрометировано | Реакция |
|---|---|
| Artifact signing key | Отзыв signer, trust epoch++, revalidate affected digests |
| CI/OIDC workload identity | Запрет identity/issuer claims, ротация CI credentials, анализ transparency log |
| Trust-policy signing/root key | Emergency root rotation через заранее независимые offline keys; полный freeze deploy |
| PostgreSQL client mTLS key | Отзыв client certificate/CRL, остановка DB role, новый сертификат и credential ref |
| PostgreSQL server TLS key | Ротация server cert/key, обновление pin/CA, блокировка клиентов до verify-full |
| Kubernetes client credential | Отзыв RBAC credential, закрытие sessions, пересоздание capability-scoped credentials |

## 8. Необходимые тесты

1. Key становится `suspected` между Guard allow и PEP dispatch — mutation не отправляется.
2. Старый AuthorizedCommand после `trust_epoch++` отклоняется.
3. Artifact с математически корректной подписью revoked key получает deny.
4. Ключ с неизвестным compromise time переводит все связанные authorization в quarantine.
5. Transparency evidence раньше подтверждённого compromise boundary обрабатывается только по
   явно заданной historical policy.
6. Один валидный signer не удовлетворяет policy 2-of-3.
7. Повторное доверие невозможно через скомпрометированный signer channel.
8. Active bindings перечисляются по key/identity без обхода или полного внешнего сканирования.
9. Автоматический rollback не выполняется без independently authorized known-good digest.
10. В PostgreSQL отсутствуют private signing keys и plaintext credentials.

## 9. Граница научного утверждения

Работа может утверждать, что протокол ограничивает последствия обнаруженной компрометации,
отзывает старые разрешения и обеспечивает трассируемую revalidation. Она не должна утверждать,
что умеет определить факт кражи ключа только по подписи или гарантированно выявить все
злоумышленные подписи до появления независимого сигнала компрометации.
