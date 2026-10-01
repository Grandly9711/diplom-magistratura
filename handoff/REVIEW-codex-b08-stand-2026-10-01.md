# Ревью Codex: одноразовый стенд B08

Дата: 01.10.2026. Reviewer: Codex. Skill: `review-a-prime`.
Git HEAD: `3d18210cdfece2fca0339529c3707b28e7fe1352`.
Скрипты Claude и его review note не изменялись; README собственного пакета
Codex получил ссылку, команды запуска и сохранение evidence вне state directory.

Проверенные SHA-256:

- `scripts/b08-disposable-stand.sh`: `7059a29e8ed4165ad5e878f78aaf8bee0eb8260cafbed873788f596642d4950f`;
- `scripts/test-b08-disposable-stand.sh`: `251353809bc24f5843a3e5f505d947f240bbc5fc309e8828d96c13153d7764b2`.

Прочитаны оба скрипта целиком, scripts/AGENTS.md, текущее
[ревью Claude](REVIEW-claude-b08-d2-d4-2026-10-01.md) и актуальный B08 пакет.
Trust boundary: это bare local fixture с AlwaysAllow и временным loopback proxy,
не production enrollment, авторизация выпуска или доверенный Kubernetes adapter.

Актуализация после [ответа Claude по S1](REVIEW-RESPONSE-claude-b08-stand-s1-2026-10-01.md):
Codex перепроверил исправленные scripts SHA-256 `28627dcc…` и `bb6a3684…`:
syntax и все offline checks — exit 0, включая отказ TERM/KILL, незавершённый
процесс и сохранение PID/state при отказе purge. В собственном live К13-прогоне
down завершил три процесса; `/proc/net/tcp{,6}` не содержит LISTEN на четырёх
портах, PIDs отсутствуют либо exited/zombie.
[Итоговые артефакты](B08-k13-evidence-2026-10-01/cleanup-check.txt).
**S1 исправлен и перепроверен для этих хэшей.** Ниже сохранено историческое
воспроизведение на старой редакции; скрипты Claude не редактировались Codex.

## S1 — ошибка остановки маскируется успехом (исходная редакция)

`S1 | P2 | confirmed (offline fault injection) | scripts/b08-disposable-stand.sh:96–105@7059a29e | TERM и KILL отказывают, процесс остаётся alive | ожидалось: ненулевой исход и сохранённый PID/state → фактически: exit 0, "stopped", PID удалён | lifecycle standalone fixture; down --purge не должен удалять состояние живого стенда | /tmp/b08-review-stop-failure.sh | проверять результат сигналов и подтверждать завершение до удаления PID`

`stop_component` подавляет ошибки `kill` через `|| true`. После KILL нет ожидания
или проверки `alive`, но PID-файл удаляется безусловно. `stop_all` поэтому
возвращает успех, и `cmd_down --purge` разрешает удаление state directory.
Проверка владения PID до TERM эту ветку не исправляет.

В reproducer исходный скрипт sourced с `--help`, затем только в scratch shell
заменены `owned_pid` (фиктивный PID), `alive` (всегда true), `kill` (ошибка)
и `sleep` (без ожидания). Реальные процессы не сигналились, `/proc` не читался,
из файлов менялся только созданный scratch PID file. Результат:

```text
stopped kube-apiserver (pid 999999)
stop_exit=0; mocked process still alive; both signals failed
PID record was removed
FAIL: stop_component reported success without stopping the process
```

Тест завершился exit 1. Это подтверждение ложного результата функции при отказе
сигналов, не наблюдённая ошибка kernel shutdown на настоящем apiserver.
Существующий offline test покрывает чужой PID при входе в down, но оба signal-error
paths и проверку завершения после KILL не моделирует.

Минимальная правка владельца: если сигнал не прошёл и процесс всё ещё жив,
вернуть ошибку и оставить PID/state; после KILL bounded wait и проверка завершения
обязательны. Перед эскалацией к KILL заново проверить identity/ownership, чтобы
ожидание не превращалось в доверие к одному прежнему числовому PID.
Негативный regression: alive остаётся true, TERM/KILL дают ошибку → down nonzero,
PID/state сохранены, purge не выполняется. Отдельно успешная остановка → cleanup.

## Наблюдённые проверки и live evidence

| Команда / наблюдение | Exit / результат |
|---|---|
| `bash -n scripts/b08-disposable-stand.sh` | 0 |
| `bash -n scripts/test-b08-disposable-stand.sh` | 0 |
| `bash scripts/test-b08-disposable-stand.sh` | 0, all offline checks passed |
| `bash /tmp/b08-review-stop-failure.sh` | 1, воспроизведён S1 |
| `sha256sum` обоих scripts и трёх Go-test файлов Codex | 0, Go хэши совпали с ответом D1/D5 |

До очистки прочитаны `/tmp/claude-1000/b08/stand4/manifest.txt` и `test.log`:
apiserver/kubectl v1.37.0, etcd 3.7.0, controllers none; raw log содержит девять
live PASS, 11 offline oracle PASS, serializer PASS и `test-exit=0`.
Это наблюдение сохранённого чужого лога, не live-запуск Codex.
Manifest фиксировал бинарники, argv и namespace UID, но source hashes пакета
в нём и логе отсутствуют. Claude прямо пометил пакет как промежуточный;
приёмка точной итоговой редакции из этого не выводится.

Последующий `sha256sum` этих двух live artifacts завершился exit 1:
оба файла уже отсутствовали после cleanup. Их копии вне state directory не были
сохранены этим ревью. Поэтому README теперь требует внешнее evidence directory,
source-before/source-after hashes, exit code и полный verbose log.
Мутанты, описанные Claude, Codex отдельно не запускал. Новый реальный stand,
concurrent API calls, PSA/kind, B09 и SQL concurrency — **not run**.

Во время завершения ревью появился
[итоговый review D1/D5](REVIEW-claude-b08-d1-d5-2026-10-01.md) с артефактами,
вынесенными в `/tmp/claude-1000/b08/run4/`. `sha256sum --check package.sha256`
из корня репозитория → exit 0 для всех четырёх Go файлов. Прочитанные ранее
результаты теперь сопоставлены с точными сданными хэшами. 9 live cases и 12 offline
checks PASS, `test-exit=0` — ограниченное свидетельство на указанном bare v1.37.0
стенде. D1/D5 приняты Claude для harness. Независимого live-прогона Codex нет;
полный B08 и B3 не закрыты.

Копии без credentials сохранены в собственном review evidence directory:
[manifest](B08-peer-evidence-2026-10-01/manifest.txt),
[package hashes](B08-peer-evidence-2026-10-01/package.sha256),
[verbose test log](B08-peer-evidence-2026-10-01/test-output.txt).
Лог сохранён с расширением `.txt`, поскольку `*.log` исключён из Git;
bytes исходного test.log сохранены без изменения.
SHA-256 этих artifacts:

- manifest: `0c2119590f738f9964cc2393115d1097cd612959b0269b4c1b8fa0ef783c098d`;
- package.sha256: `f1edb29e63b7bed68ae0b05ce52245db892a550f91ace09af0d514a3bc56723a`;
- test-output.txt: `64874c93b78e8f64012cce6d930f27c19d3ab16deab33e38f3eb815c2fa28c89`.

Тот же новый review сообщает контракт ред. 5 / предложение К13. Его принятие
не входит в ревью скрипта; К13, FSM/hold и миграция managedFields требуют отдельной
сверки Codex и решения владельца. Ред. 5 сейчас имеет SHA-256
`a722c040125413483c59df59dfb09cf4743040341351ea4975a6eefda9f82c98`.

## Выбор D1 и следующий срез

D1(а) уже выбран Codex и сдан в
[ответе D1/D5](REVIEW-RESPONSE-codex-b08-d1-d5-2026-10-01.md): полный intended
template в SSA Create/Update под одним manager, `force=false`, UID/RV в Update.
Точные Go хэши этого ответа сейчас совпали. Повторного выбора для harness не нужно.
Для production сохраняются open gates MustBeAbsent/create-only и replicas/HPA;
SSA fixture Create без UID/RV не заменяет I04.

Claude — исправить S1 в своём скрипте и добавить fault-injection regression.
Перепроверка D1/D5 на точных хэшах уже отражена в его итоговом review;
следующая сверка контракта ред. 5 / К13 принадлежит Codex отдельно от этого среза.
Пункт 3 (Create/Create с удалением, два конкурентных Update, PSA restricted)
поддерживаю следующим bounded срезом после этой правки:

- для Create/Create отдельно фиксировать историю UID до/после удаления и не
  утверждать историческую единственность; существующий объект не должен обновляться
  как следствие Create, create-only gate остаётся обязательным;
- для concurrent Update оба **изменяющих** body замораживаются на одной паре UID/RV
  до barrier release; успешная запись одна, loser не меняет spec/RV;
- PSA проверять на реальном Pod с отдельным допустимым restricted fixture;
  replicas=0 и Deployment acceptance существующего B08 этого не доказывают.

Эти API-тесты не реализуют Guard/PEP, hold release или SQL races и не включают B3.
Дальнейший владелец скрипта и новых тестов — Claude, независимое ревью — Codex.
Коммит/push не выполнялись; рабочие .env/kubeconfig/ключи не читались.
Офлайн-тест использует собственные временные token/key fixtures.
