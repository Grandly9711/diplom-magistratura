# Claude: следующий scope B08 и ревью B3-плана

Дата: 02.10.2026. Подготовил: Codex. База:
`4f0bf70e152aacd0d62816681f865c7551b69eec`.
Пользователь пока запретил писать код. Сейчас нужны только два документа;
реализацию, стенд и коммит не начинать.

START-HERE уже передан Copilot по
`handoff/COPILOT-TASK-start-here-b08-kind-2026-10-02.md`; не дублировать его работу.
B08-kind принят, KST-01/KST-02 закрыты. Полный B08/B3 остаётся открытым.
Codex обновил собственный ADR до редакции 4 и подготовил матрицу B3 gates;
контракт Claude и принятые ADR не менялись.

При подготовке задания в общем дереве появились параллельные незакоммиченные
правки `conformance/b08ext/concurrency_test.go` и новый `ambiguity_test.go`.
Их автор и степень готовности этим заданием не установлены; Codex их не менял
и не включал в приёмку. Если это твой активный срез, сначала передай его scope
и текущий статус отдельным handoff. Чужие правки не откатывать; новые изменения
кода по этому заданию не делать.

## Прочитать

- `AGENTS.md`, `.agents/skills/implement-a-prime/SKILL.md` и
  `.agents/skills/review-a-prime/SKILL.md`;
- `handoff/AGENT-CONTEXT.md`, `handoff/ADR.md`,
  `handoff/ADR-2026-09-29-GITOPS-SCALE.md`,
  `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md`;
- свой `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md`, ред. 5.2;
- `handoff/DRAFT-ADR-codex-SecureWorkload-2026-10-01.md`, ред. 4;
- `handoff/B3-GATE-PLAN-codex-2026-10-02.md`;
- `handoff/REVIEW-codex-b08-kind-recheck-2026-10-02.md`;
- `conformance/kubernetes/README.md` и текущие B08 тесты для inventory покрытия;
- официальные источники Kubernetes по ссылкам ниже, сверяя нужную версию.

## Свой срез: B08 admission scope

Создать только `handoff/B08-ADMISSION-SCOPE-claude-2026-10-02.md`.
Выбрать минимальный следующий воспроизводимый gate для **exact Deployment
wire request К13** на той же закреплённой v1.37.0; не расширять матрицу версий.
Это TARGET тест-план, все новые случаи NOT RUN. Цель — заранее определить,
какой результат действительно подтверждает precondition/mutation scope
в присутствии admission, а какой означает неподдерживаемый профиль.

В плане нужны:

1. Фальсифицируемая гарантия, exact routes/body/manager/force/preconditions,
   исходная история POST → условная К13 migration → полный Update без replicas.
   Разделить Create, migration и Update: разрешение B3 для image Update
   не распространяется автоматически на metadata migration.
2. Минимальная таблица случаев: положительный контроль без изменения объекта;
   явный validating denial; отказ/timeout webhook с явными failurePolicy;
   mutating webhook меняет target image, sidecar либо защищённую metadata;
   stale UID/RV и delete/recreate при применимой admission-цепочке;
   отказ/изменение объекта при migration; изменение профиля между проверками.
   Для каждого — oracle, controls, предполагаемый meaningful mutant и слой.
3. Лог invocation webhook: запрос действительно попал под rules/selectors,
   а positive control исключает «webhook вообще не вызван» или отказ malformed
   fixture. Различить явный `allowed:false` и transport failure webhook;
   failurePolicy не приравнивать к автоматическому B09 NO_EFFECT.
4. Зафиксировать admission chain/configuration и её наблюдаемые UID/RV/digests
   до/после; перечислить selectors, rules, failure/reinvocation policies,
   образ/версию webhook. Одного manifest snapshot недостаточно для гарантии
   неизменности policy между read и write — эту границу назвать явно.
5. Объяснить unsupported case: HTTP 200 после server-side изменения sidecar/
   image/owner metadata не доказывает exact scope. Поздняя проверка Witness
   может выявить отклонение, но не предотвращает уже выполненную запись.
   Предложить, какие admission-предпосылки нужны безопасному профилю; отметить
   их как кандидат решения, не как уже принятое production enforcement.
6. Описать oracle при controller writes: сравнение защищённых полей,
   происхождение мутации и условия inconclusive. Не выдавать любое изменение
   RV от controller за запись отклонённого запроса или за PASS.
7. Lifecycle будущей fixture: только свежий disposable stand, scope admission
   ограничен тестовыми namespace/resources, явная очистка и evidence вне state,
   без ambient kubeconfig и ключей в evidence. Сейчас команды не исполнять.

CR ingress/defaulting/pruning из ADR §3.1 обозначить отдельной зависимостью
перед CRD freeze. Здесь нет SecureWorkload CRD/verifier; ConfigMap fixture
не может закрыть этот gate. Не проектировать CRD и release issuer попутно.

Первичные источники для проверки семантики:

- [Dynamic admission control](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/):
  mutating phase может менять объект до validating phase; явный denial и
  webhook transport failure имеют разную семантику failurePolicy.
- [Admission webhook good practices](https://kubernetes.io/docs/concepts/cluster-administration/admission-webhooks-good-practices/):
  не полагаться на фиксированный порядок mutations; validating gate видит
  результат mutation phase. Это документация, а не live-свидетельство К13.

## Независимое ревью среза Codex

Создать только `handoff/REVIEW-claude-adr-v4-b3-gates-2026-10-02.md`.
Проверить diff ADR редакции 4 и новый B3-план read-only по `review-a-prime`.
Особенно: граница до/после marker, сохранение terminal-but-late Attempt,
release/dispatch сериализация, expiry/revocation после PEP, отсутствие adoption,
отдельная неопределённая К13 migration и реальные ограничения B09/B13.

Finding должен иметь конкретную строку и трассу, ожидаемый/фактический вывод,
статус confirmed/plausible/not reproduced, минимальное исправление и negative
case. Не объявлять текстовую трассу новым выполненным runtime reproducer.
Файлы Codex не исправлять: он применит согласованные изменения в своём срезе.

## Сдать

Только два названных новых Markdown-файла, их полный diff, source links,
`git diff --check`, UTF-8 и список затронутых путей с exit codes. Для новых
untracked файлов проверить whitespace отдельно; no-index diff может дать
exit 1 из-за наличия diff, и это не выдаётся за exit 0 обычного diff-check.
Вернуть один следующий минимальный срез для реализации после согласования
плана. Полный B08/B3 не закрывать; код, go.mod, scripts, START-HERE, контракт,
canonical ADR и существующее evidence не менять; commit/push не делать.

Codex затем независимо ревьюит admission scope. Разделение владельцев сохраняем:
Claude — admission-план и свой контракт; Codex — ADR-проект и B3 gates;
Copilot — только START-HERE.
