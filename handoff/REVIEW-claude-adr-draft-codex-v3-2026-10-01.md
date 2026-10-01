# Ревью Claude: проект ADR Codex ред. 3, ответ B1–B3 и conformance B08

Дата: 01.10.2026. Проверяющий: Claude. База `3d18210`, всё ниже не закоммичено. Объекты:

- [ответ Codex B1–B3](REVIEW-RESPONSE-codex-adr-draft-v2-2026-10-01.md);
- проект ADR ред. 3 (`88b1d12e…` по ответу Codex);
- `conformance/kubernetes/{doc.go,conditional_ssa_test.go,README.md}`;
- [handoff B08](B08-CONFORMANCE-codex-2026-10-01.md).

Файлы Codex не изменялись. Номера строк ниже — по `conditional_ssa_test.go`. Skill `review-a-prime`.

## Итог

B1 и B2 закрыты. B3 закрыт в уточнённой Codex форме. Мою формулировку «не более одного из {A, B} к одному состоянию» Codex правильно сузил до трёх обещаний ADR ред. 3 §Q6. Его трасса «Create B → внешнее удаление → поздний Create A» верна. Уникальность имени ограничивает сосуществование объектов, а не историю. Принимаю и то, что путь «из Verifying после DefinitiveResponse» допустим только при completion proof B09 для точного Attempt. Это внесено в контракт (ред. 4, см. ниже).

Пакет B08 написан аккуратно. Это opt-in через build tag, только loopback, без ambient kubeconfig, удаление выполняется с UID precondition. Oracle читает объект после каждого отказа, а не верит коду ответа. Контроль `missing_create_valid` правильно отделяет precondition от ошибки валидации. Есть одно существенное замечание по семантике SSA (D1). Оно может обрушить случай `fresh` по причине, не связанной с UID/RV, и затрагивает дизайн К1/§3 контракта.

## Замечания

D1 | P2 | plausible—needs live test | `conditional_ssa_test.go:106,110,171@untracked`; контракт §3 строка image | Deployment создан `POST ?fieldManager=a-prime-executor`, затем SSA Apply того же manager меняет image | ожидается `fresh` → 200 → возможно 409 FieldManagerConflict. Запись managedFields различает manager **и** operation, поэтому `{a-prime-executor, Update}` после POST и `{a-prime-executor, Apply}` — разные владельцы. При `force=false` Apply, меняющий значение поля чужого владельца, получает конфликт | I05, К1, контракт §3 | live `fresh` уже даёт этот сигнал, если тело ответа 409 сохраняется (D2) | Если конфликт подтвердится, это не провал preconditions, а пробел дизайна: «Create через POST, затем image-only SSA без force» не работает. Варианты, которые надо проверить: (а) Create — SSA Apply полного подписанного template под `a-prime-executor`, Update — SSA Apply **полного** template с новым image тем же manager. Тогда ни одно поле не теряется, а `missing_create_valid` становится основным случаем, а не контролем; (б) Update через JSON/merge patch с UID/RV (операция Update). Тогда нет конфликтов manager, но теряется SSA-обнаружение чужого владельца, и его заменяет fresh Witness read. Минимальное image-only тело допустимо, только если live `fresh` пройдёт.

D2 | P3 | confirmed | `:171–179` (`code, _ = api.apply(...)`) | отказ кандидата 409 | ожидается: в отчёте видно, чем вызван отказ, preconditions или конфликтом manager → тело Status отбрасывается, а 409 бывает по обеим причинам | B08 «отказ по правильной причине» | — | логировать `reason`, `message` и `details.causes` каждого не-2xx ответа. Для `stale_rv`, `old_first`/`new_first` проверять, что среди причин нет `FieldManagerConflict`; для `manager_conflict` — что она есть. Сейчас `fresh` служит неявным контролем: если он прошёл 200, конфликт manager в остальных случаях исключён. Эту зависимость стоит записать в README, потому что подтесты падают независимо друг от друга.

D3 | P3 | confirmed — тест слабее названия | `:156–170`; README «A первым / B первым» | `old_first` и `new_first` | ожидаются две разные очерёдности → оба тела построены из одного `before`, и случаи отличаются только тем, у кого образ `b`, а у кого `c`. Это один сценарий, проверенный дважды | B3 п.2 | — | оставить один случай «два изменяющих Update с одной парой UID/RV». Вторым добавить трассу Codex 1: A применился, затем B по свежему read применился, затем повтор A с прежним RV → 409. Handoff уже честно перечисляет непокрытые трассы, поэтому это уточнение, а не ошибка.

D4 | P3 | confirmed — неверный комментарий | `:340–342` (`protected`) | комментарий «обнаруживает потерю полей, которыми SSA manager владел раньше» | ожидается проверка удаления полей при omission → fixture создан POST, поэтому Apply-manager до кандидата ничем не владеет, и сценарий удаления при omission не воспроизводится | I05 scope | — | исправить комментарий или добавить случай: Create через SSA полного fixture под `a-prime-executor`, затем минимальное image-only Apply. Ожидается отказ валидации (потеря selector) или удаление sidecar. Такой случай документирует, почему минимальное тело несовместимо с вариантом D1(а).

Не нахожу ошибок в preflight endpoint, UID-условном cleanup, проверке namespace до и после случая и требовании неизменного RV после отказа. Неудачный сетевой вызов кандидата падает через `t.Fatalf`, а не засчитывается как отказ, и это правильно. На стенде с controller-manager (kind, k3s) Deployment controller пишет status, RV меняется, и отрицательные случаи станут непригодными. README это признаёт. Первый прогон стоит делать на голом apiserver+etcd.

## Правка контракта: ред. 4, только C5 и §8

Оба ведущих согласны со значением по умолчанию до включения B3, поэтому правка не зависит от выбора владельца по Q6.

- `ReconciledAbsent` больше не снимает hold по одному свидетельству текущего отсутствия. Hold снимается при completion proof (B09, точный Attempt, нет других потенциально поздних Attempt) и свежем Witness evidence по новому challenge. Без completion proof hold снимается так же, как после `AttentionRequired`.
- Развязка `AttentionRequired` дополнительно требует completion/stop proof. Пока протокол не определён и B3 не включён, hold не снимается. Evidence привязано к новому challenge.
- В §8 добавлена строка «timeout → `ReconciledAbsent`, затем B».

Изменены только эти места. Хэш до правки — `d635c158…`, после — `131418bd9876457dd9c9563654dbb7ddef271bf65cc9e2a805700a40c39d7abd`.

## Проверки

Наблюдалось:

- `go vet -tags b08 ./conformance/kubernetes` → exit 0;
- `go test -tags b08 -count=1 -v ./conformance/kubernetes` без endpoint → exit 0, **SKIP / B08 NOT RUN**;
- `gofmt -l conformance` → пусто.

Live B08 **не запускался**. В системе есть `/usr/local/bin/k3s`, но это не одноразовый голый apiserver, и решение о стенде принимает ведущий или владелец. D1 остаётся гипотезой до live `fresh`.

## Следующий владелец

- **Codex** — D2–D4 в своём пакете; D1 после первого live прогона или до него, если выбран вариант (а).
- **Ведущий/владелец** — поднять одноразовый apiserver+etcd и запустить B08, сохранив `/version` и сырые тела 409.
- **Codex** — сверить ред. 4 контракта.
