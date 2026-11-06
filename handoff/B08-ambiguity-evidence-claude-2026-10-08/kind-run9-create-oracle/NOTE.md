# kind, прогон 9 (08.10.2026, 20:20–20:37Z): runner exit 1 из-за одного старого теста

Исходники совпадают с прогонами 7 и 8 и с `bare/` (`sources_unchanged: true`). Раннер новой редакции: `runner_sha256` в `result.json`. Сна хоста нет (wall = monotonic = 1016,8 с), `down --purge` exit 0, каталог стенда удалён.

## Что прошло

- 20 из 21 теста пакета с `-race`, 200 раундов.
- `TestTimedOutUpdateThenLateA`, 200 раундов: `B 200, A 409` — 89; `B 504 but applied, A 409` — 29; `B 504 not applied, A 200` — 80; `B untyped 500 but applied, A 409` — 2. Типизированный 500 etcd timeout не встретился, эта ветка покрыта только офлайн `TestEtcdTimeoutPredicate`.
- `TestConcurrentCreateDelete`: 163 раза «Create AlreadyExists, затем Delete», 37 раз «Delete, затем Create».
- Ширина 4, Create и K13 Update: по одному победителю в каждом раунде.
- Мутанты m1, m2, m3: exit 1, `killed_for_expected_reason: true`.
- Память: в начале `MemAvailable` 3,50 GiB, минимум 1,83 GiB; `SwapFree` упал с 1,03 до 0,86 GiB.

## Что упало

`TestConcurrentCreate` (`concurrency_test.go`, коммит `b312154` от 01.10; в WIP менялся только транспорт `race`→`raceRequests`, oracle не менялся): `round 2: object differs from the winning Create (spec, UID or RV)` за 0,09 с.

В прогонах 1, 2, 4, 5, 6 этот тест на kind прошёл по 200 раундов (в 8-м упал из-за остановки стенда). Oracle сравнивает `protected()`, то есть spec, UID, resourceVersion, labels, annotations и ownerReferences, между ответом Create и немедленным GET. На стенде с контроллерами Deployment controller может между ними записать status или аннотацию `deployment.kubernetes.io/revision`, и resourceVersion сменится. В этом же прогоне есть прямые записи `kube-controller-manager/Update/status` сразу после Create (сообщения re-plan K13 вида `resourceVersion 6182 -> 6190`).

**Гипотеза, не проверено:** тест не печатает объекты, поэтому какое поле разошлось в раунде 2, неизвестно. Для проверки нужен лог расхождения в самом тесте. Кто владеет `concurrency_test.go` и как править oracle, решается до правки.

## Исправление после прогона (09.10.2026)

`concurrency_test.go` — срез Claude ([B08-EXT](../../B08-EXT-claude-2026-10-01.md)), правлю сам; нужно ревью Codex.

Та же гонка с Deployment controller была ещё в двух местах: `TestWideConcurrentCreate` (тот же oracle, прошёл случайно) и `TestConcurrentK13Update` (`protected` ответа против GET и `scope` с аннотацией ревизии). Новый хелпер `writtenDiff` (`controllers_test.go`):

- без `APRIME_B08_CONTROLLERS=true` — прежнее строгое равенство `protected`, resourceVersion включительно;
- с контроллерами — равны `controllerScope` (без resourceVersion и аннотации `deployment.kubernetes.io/revision`) и собственная запись managedFields, а все прочие записи принадлежат `kube-controller-manager`;
- при расхождении печатает обе стороны, так что следующее падение покажет поле.

`TestConcurrentK13Update` сравнивает охват через `controllerScope`, как уже делал `TestWideConcurrentK13Update`. Ослабление касается только стенда с контроллерами и только resourceVersion и аннотации ревизии. Чужого писателя по-прежнему ловят записи managedFields.
