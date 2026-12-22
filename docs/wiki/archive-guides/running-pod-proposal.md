# Предложение профиля Running Pod v2

<details>
<summary>На других языках</summary>

**Русский** · [English](running-pod-proposal.en.md) · [简体中文](running-pod-proposal.zh-CN.md)

</details>

[Обзор](../../../README.md) · [Справочник модулей](../modules.ru.md)

В пакете предложения описаны шаблон ресурса, поля контейнера и ограничения ServiceAccount. Схема и примеры показывают допустимые изменения контракта на дату обсуждения.

**Что проверить**

Хеши пакета закреплены в манифесте. Реализованный профиль и актуальные проверки доступны в conformance/runningpodv2.

**Объекты и поля**

| Элемент | Как его читать |
|---|---|
| Заранее заданные параметры | Цель, digest разрешённого образа, план и полномочия участника задают область решения. Сравнивайте с запрошенной операцией до исполнения. |
| Запись допуска | Идентификатор попытки или маркера связывает решение с журналом отправки. Фактическое состояние ресурса устанавливается последующим наблюдением. |

Реализация · [profile.schema.json](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/profile.schema.json)

Проверка или материалы · [probe.py · main](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe.py#L143)

[Определения](../entities.ru.md#plan) · [Алгоритм](../workflows.ru.md#admission) · [Криптография и допуск образов](../cryptography.ru.md)

[Первоисточник](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/README.md)

<a id="record"></a>

<a id="proposed-running-pod-v2--reviewable-contract-and-probes"></a>

## Proposed, работающий под управлением Pod v2 — обзорный контракт и зонды

Решение **PROPOSED, NOT ACCEPTED, NOT IMPLEMENTED IN A′.**: [Бегущий Pod ADR](../records/handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.ru.md). Этот набор содержит точную предложенную замкнутую схему, иллюстративные тела old/new, их [контрактный дифф](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/contract.diff) и управляемые изолированные эксперименты. Существующие производственные v1, золотистые bytes/hashes и подписанные профили не изменились.

Выбранная политика: один replica/Recreate, точно зарегистрированный image/target и выделенный режим работы приложения SA, никаких прогнозируемых переопределений token/volumes/env/command, UID/GID10001, корень nonroot/no escalation/dropALL/RuntimeDefault/read-only; точные границы ресурсов CPU/memory / хранения в схеме. Время выполнения compatibility/prerequisite регистрация, полная интеграция v2 release/capsule/observer/outcome остаются одобренной будущим владельцем работой. Эти скрипты не могут включить v2 в продукт.

<a id="actual-candidate-observations"></a>

### Фактические замечания кандидатов

- `evidence/contract-01`: разрешенный договор и 16 правильно подписанных запрещенных органов; фактическая проверка OpenSSL Ed25519/DSSE PAE предшествует каждому отказу в политике. Отказ от подписи и удаление отказа от токена являются отдельными элементами управления.
- `evidence/live-01`: те же подписи клиентов плюс 16 фактических прямых случаев API Forbidden под отдельным мутатом только для создания SA; восстановленный отказ от иностранного SA добавляет еще один 403. Связывающее удаление принимает инородный SA Deployment с201 и обнаруживается; точное восстановление плюс разрешенные к созданию работы. Один фактический Pod работает с UID10001/capabilities0 и не проверяется token/credential/socket mounts/env. Source pins/cleanup. Это собственный эксперимент kind1.37/Cilium1.20.4, а не поддерживаемый производством кортеж или принятый путь A′.
- `evidence/live-02` повторяет эксперимент с обязательными сравнениями **все** фактического Pod /container UID/GID/nonroot/seccomp, политики image/pull, возможностей файловой системы escalation/root и полей ресурсов с подписанным желаемым телом.
- `evidence/v1-compat*`: тест Go показывает, что текущий кодек v1 принимает старый пример и отвергает предложенный v2. К принятому производственному пути не было добавлено ни теста Go, ни парсера v2.

Отказы клиентов покрывают токен mount, иностранные SA, корневые UID, privileged/escalation, hostPath, hostNetwork/PID/IPC, добавленные возможности, Secret volume/env, несанкционированное изображение, избыток resource/replica, зарубежные целевые name/namespace. Direct API тела являются теми же криптографически действительными тестовые данные; недействительная подпись не заменяется тестом политики. Политика безопасности ограниченного кандидата CEL копируется под разными именами с дополнительными ограничениями v2; полная схема сервера closed/default-aware и независимая работающая Pod Witness являются будущими воротами принятия.

Сохраняются только открытый ключ и /envelopes/desired. закрытый ключ, токен Mutate и оператор kubeconfig являются эфемерными и никогда не устанавливаются в приложение. Запечатанное изображение тестовые данные является публичным зондом царапин configID `sha256:e7d8f92bf1981be8e7affdf3818be610c3cd403819bc4fbacefa0961900758a7`, полученным из существующего зонда configID817846c2 без учетных данных, установив его публичный CMD. Его фактически импортированный манифест дайджест, схема дайджест и точный подписанный орган дайджест находятся в каждом контексте запроса. Ни один из изобретенных реестров signature/provenance не был зарегистрирован.

<a id="reproduce-with-prepared-dockertool-cache"></a>

### Воспроизведение с подготовленным кэшем Docker/tool

Run из корня репозитория; используйте новый каталог вывода и неиспользованный частный /24. Изображение Debian Go включает в себя установку Python/OpenSSL. No Alpine/host или кластер пользователей.

```sh
APRIME_PROPOSAL_ROOT="$PWD/handoff/PROPOSED-RUNNING-POD-v2-2026-11-09"
docker run --rm --pull=never --network none --read-only --cap-drop ALL \
  --user 1000:1000 --tmpfs /tmp:rw,mode=1777 \
  --mount "type=bind,src=$APRIME_PROPOSAL_ROOT,dst=/proposal,readonly" \
  --mount "type=bind,src=$APRIME_PROPOSAL_ROOT/evidence,dst=/output" \
  sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c \
  python3 -I -B /proposal/probe.py --output /output/new-contract

# Require the declared base imageID817846c2 before building this local fixture.
docker build --pull=false --network none \
  -f "$APRIME_PROPOSAL_ROOT/running-probe.Dockerfile" \
  -t aprime-running-pod-candidate:20261109-v2 "$APRIME_PROPOSAL_ROOT"

python3 -I -B "$APRIME_PROPOSAL_ROOT/probe_live.py" \
  --output /tmp/new-proposed-pod-v2 \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.99.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci

python3 -I -B "$APRIME_PROPOSAL_ROOT/probe_v1.py" --output /tmp/new-v1-compat
```

Примеры конкретных тел содержат точные иллюстративные байты (без добавления новой линии). `contract.diff` показывает структурные различия для обзора; это не представление байта. Отдельный экспериментальный тип полезной нагрузки аутентифицирует profile/schema/body дайджест; это не полное разрешение на выпуск продукции, и ни один потребитель v1 не принимает его. Реальная реализация v2 требует, чтобы ADR независимо сохранял полный контекст выпуска, квалификацию profile/platform и контрольные ворота по умолчанию после принятия владельцем.

Манифесты устанавливают последовательность этого авторского эксперимента, а не независимое принятие. Аудит архитектуры Full/general все еще откладывается.
