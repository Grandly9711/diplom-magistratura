# Claude: исправить WD-01 и завершить отчёт B08 — 09.10.2026

**Статус: исходное задание выполнено и перепроверено на ред. 2.**
[Заключение Codex](RECHECK-codex-b08-ambiguity-wd01-2026-10-09.md): WD-01/AD-01
закрыты, код рекомендован к приёмке. Осталось новое неблокирующее уточнение
AD-02 в одном предложении отчёта; live-прогоны для него повторять не нужно.
Текст исходного задания ниже сохранён для истории.

Основание — текущая передача результатов и указание владельца «пока продолжи
работу с claude». Следующий шаг по срезу Claude — узкая правка по независимому
[ревью Codex](REVIEW-codex-b08-ambiguity-and-written-diff-2026-10-09.md).
Это продолжение текущего среза; чужой paused application-код к нему не относится.

## Исправление

`writtenDiff` всё ещё отвергает допустимый controller-переход:
Create без annotations → GET с одной аннотацией ревизии. После удаления
ревизии сравниваются nil и пустая карта. WD-01 воспроизведён на двух real
snapshots из kind №10; proposed narrow fix проверен через overlay.

1. Нормализовать пустой остаток annotations в двух projections **только
   внутри kind-ветки `writtenDiff`**. Можно выбрать иной узкий эквивалент;
   исходный strict bare path, spec/UID/protected metadata, own entry и
   foreign-manager rejection должны сохраниться. Не просто игнорировать
   весь annotations или managedFields.
2. Внести в свой пакет детерминированные офлайн tests: absent→revision-only
   допустим на kind; RV-only отказ на bare; обычная аннотация/spec/UID/own
   entry mutation отвергается; foreign manager со status-only записью
   отвергается при одинаковом scope, чтобы отказ не маскировался другим
   условием. Покрыть symmetric revision removal и сохранение других
   annotations, если нормализатор работает с обоими snapshots.
3. Повторить mutant, удаляющий foreign-entry rejection. Codex уже получил
   ожидаемый FAIL; исходные tests Claude должны обнаруживать его тоже.
   Можно использовать подход из
   [review-tests.go.txt](B08-written-diff-review-evidence-codex-2026-10-09/review-tests.go.txt),
   адаптировав fixture к тестам пакета. Офлайн тестам endpoint не нужен.

Не менять `protected` для bare. Если вместо локальной нормализации меняется
общий `controllerScope`, сохранить strict bare scope во всех его callers:
он также используется непосредственно в Update oracle. Новый regression
должен быть красным на текущих peer hashes и зелёным после правки.

## Проверки и отчёт

После fix сохранить новую редакцию/hash manifest, focused offline/race
checks и новый зелёный kind baseline. Для сдачи повторить предусмотренные
200 раундов и контрольный bare на одинаковых новых hashes, включая прежние
m1–m3 и новый deterministic foreign-check mutant. Evidence хранить в новых
каталогах; прежние kind №10/bare и review reproducer не перезаписывать.
Сохранить обычный repository gate и его фактический результат. Известный
красный `application` не исправлять и не скрывать в этом срезе.

Итоговый [отчёт Claude](B08-AMBIGUITY-claude-2026-10-09.md) уже появился
во время Codex review и прочитан. Обновить его по итогам исправления и
отдельно отразить:

- kind №10: 19 top-level + 2 subtest PASS; 200 раундов относятся к шести
  cyclic probes. Два top-level tests — офлайн.
- bare: 10 top-level + 2 subtest PASS и 3 controller SKIP; ещё **6 admission
  tests исключены `-skip '^TestAdmission'`**. Не называть это полным пакетом.
- m1–m3: kind-only, без `-race`, максимум 30 раундов; указать фактические
  failure reasons. M2 в №10 погиб на `409 FieldManagerConflict`, а не на
  доказанном overwrite.
- WD-01: описать баг и новую проверку; branch foreign manager проверена
  офлайн и мутантом, live foreign write не наблюдалась. Не выдавать manager
  label за authenticated author/provenance.
- typed-500: strict predicate и его 8 mutants зелёные по Codex recheck,
  но на принятых live baseline этот ответ не встретился.
- №9: прежний oracle не печатал diff; controller race — объяснение,
  точное разошедшееся поле не доказано. №8/9 оставить как failed history.
- AD-01: тела запросов **собраны** до barrier, а `json.Marshal` выполняется
  в каждом `send` после release. Текущая фраза «сериализуются заранее» неверна.
- R1/R2: явно сохранить ограничение неперезапущенных admission mutants;
  при повторной сдаче желательно повторить связанные негативные controls
  K13 success criterion на новых hashes. Неатрибутированные «9 из 15 /
  10 из 21» не считать приёмочным evidence без исходных логов.
- общий gate красный в paused Codex application; это отдельный незавершённый
  срез. B08/B3/B09 production gates этим отчётом не закрываются.

Передать Codex новый diff, отчёт, source hashes и exact evidence paths для
recheck WD-01. Коммит/публикация в это задание не входят. `.wslconfig` для
данного code/test fix не требуется; настройки хоста остаются отдельным вопросом.
