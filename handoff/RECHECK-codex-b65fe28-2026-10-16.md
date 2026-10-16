# Авторская перепроверка общего среза README/recovery

Codex, 16.10.2026, `review-a-prime` и `implement-a-prime`. По поручению
владельца заново проверен `b65fe28` относительно `fac189d`. Это самопроверка,
не независимое ревью Claude. В текущем дереве его итогового отчёта по
003/002/К24 по-прежнему нет; WIP Claude не менялся.

## Найдено и исправлено

`R65-01 | P3 | confirmed, fixed | handoff/WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/reviewed.json и audit.py@b65fe28 | сообщение Claude изменилось после фиксации SHA | ожидался отказ при несовпадении reviewed hash → старый аудитор завершался exit 0 | целостность состава авторской проверки | check-manifest.py, before_stale_manifest_accepted | проверять полный набор reviewed paths и каждый digest до импорта runner`

Сохранённый SHA сообщения начинался с `fd5f9847`, фактический в b65fe28 —
`61b30ab6`. Это ошибка метаданных проверки: SQL, исходники runner и снимки
живого прогона совпадали. Исправлены SHA метаданных и сам аудитор, который
теперь проверяет все семь обязательных файлов. Удаление записи манифеста
также даёт отказ. Исходные SQL-логи, снимки и run1 не переписывались.

`R65-02 | P3 | confirmed (документация), fixed | README.md, связь с Argo CD@b65fe28 | описание Healthy через «аттестация относится к generation» | ожидалось точное условие status.observedGeneration == metadata.generation → использована неоднозначная фраза; AttentionRequired отдельно не назван | соответствие контракту §2.2 | сверка DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md:125–127 | привести предикат статуса и mapping Degraded буквально`

README теперь явно называет `Verified=True`, непустой
`status.attestation.digest` и равенство `status.observedGeneration` текущей
generation; `Rejected` и `AttentionRequired` дают Degraded. Аттестация
описывает Operation/Attempt и dispatch authorization, а не поле generation
CR. Проверка статуса Lua и криптографическая проверка результата CI разделены.
Это уточнение TARGET-документации; кода Lua в репозитории пока нет.

`R65-03 | P2 | confirmed, fixed | evidence SQL-регрессий и .gitignore@b65fe28 | запуск аудитора из файлов Git | ожидалось полное воспроизведение → обязательные .log отсутствуют в коммите из-за *.log, FileNotFoundError | переносимость evidence | before_missing_committed_transcripts и три аудитора из index-only копии | добавить девять существующих транскриптов и узкие исключения .gitignore`

Локальное дерево скрывало ошибку упаковки. В общий коммит добавлены два лога
recovery, четыре лога обоих journal runs и три файла исходного finalize
(две регрессии и preflight probe). Их байты не менялись. Исключения действуют
только внутри соответствующих evidence-каталогов. Проверка временной копии
теперь берёт входы только из Git index, без ignored-файлов рабочего дерева.

## Воспроизведение

[check-manifest.py](RECHECK-codex-b65fe28-2026-10-16-evidence/check-manifest.py)
запускает настоящие старый и исправленный аудиторы на временных копиях
входов. PostgreSQL не используется, исходные файлы не меняются. Все шесть
контролей приняты:

1. Старый аудитор принимает устаревший reviewed hash — дефект воспроизведён.
2. Исправленный аудитор принимает текущие согласованные входы.
3. Правка сообщения без обновления SHA даёт exit 1 с точной диагностикой hash.
4. Неверный SHA даёт тот же обязательный отказ.
5. Отсутствующая запись даёт exit 1 с диагностикой состава манифеста.
6. Старый состав коммита без SQL-транскриптов даёт точный FileNotFoundError;
   исправленный состав проходит аудит, используя только включённые в Git файлы.

```sh
python3 -I -B handoff/RECHECK-codex-b65fe28-2026-10-16-evidence/check-manifest.py
python3 -I -B handoff/RECHECK-codex-b65fe28-2026-10-16-evidence/check-index.py
python3 -I -B handoff/WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence/audit.py
```

Первый запуск нового контрольного скрипта не был принят: git show из
временной копии не находил репозиторий. Setup исправлен явным read-only
GIT_DIR исходного репозитория. Эти ошибки не засчитаны как обнаружение
дефекта; сохранены отдельно в `setup-rejected/`.

## Наблюдаемые результаты

- Живой повтор неизменённого `finalize_recovery.py` на собственном PostgreSQL
  18.6 прошёл: **2 ожидаемых RED, 16/16 мутантов, 30/30 GREEN,
  31/31 регрессий**, 89.065 с. Cleanup=true, sources_unchanged=true,
  host_suspended=false. Команда:
  `python3 -I -B conformance/operationstore/postgresql/finalize_recovery.py --output /tmp/aprime-b65fe28-recheck-20261016`.
  [Итог run.json](RECHECK-codex-b65fe28-2026-10-16-evidence/sql-live-recheck.json)
  сохранён в Git; полные sessions/commands этого повтора находятся в указанном
  `/tmp`-каталоге. Полный исходный run1 остаётся в прежнем evidence.
- Полный Go-прогон с `-race -count=1 -json` повторён вне sandbox с
  `GOCACHE=/tmp/diplom-go-cache`, Go 1.27.1: exit 0, без FAIL/data race.
  Один тест генератора пропущен; live Kubernetes, PostgreSQL и TLC этот
  Go-прогон не запускает. [Лог](RECHECK-codex-b65fe28-2026-10-16-evidence/go-test.jsonl).
- Python syntax, локальные ссылки, хэши, точные SQLSTATE и серверные lock
  barriers проверены; сводка —
  [checks.json](RECHECK-codex-b65fe28-2026-10-16-evidence/checks.json).

Остальные утверждения README сверены с кодом, принятым контрактом, прежними
ревью и evidence. Дополнительных дефектов в рассмотренном объёме не найдено.
Новые Go-порты, runtime, C5 и FZ-матрица по-прежнему не реализованы/не приняты
этим срезом. Криптографический verifier и сквозной путь Argo CD не заявляются.

## Замена коммита

Read-only `git ls-remote --heads origin main` показал `fac189d278029c3f9752fda0d7f4a3c27a4fcca7`:
b65fe28 на сервер не отправлен. По прямому разрешению владельца он заменяется
через `git commit --amend`, сохраняя все его полезные изменения и добавляя
исправления выше. Reset рабочего дерева и force-push не требуются. Чужие WIP
и qodana.yaml остаются вне коммита; SQL и прежние runners неизменны.
