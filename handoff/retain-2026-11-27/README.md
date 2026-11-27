# Проверенная версия SecureWorkload Retain v2

В Git-коммите `0439934f93fa271a8ea5f04eefbc679d52280574` сохранены 69 файлов проекта, вошедших в сборку Retain для Linux/amd64, и 39 миграций OperationStore. Для каждого файла SHA-256 сверен с описью исходников предыдущей приёмки. Версии трёх модулей Go заданы их файлами `go.mod` и `go.sum`. Исходный HEAD проекта — `947e2c3b`. У измеренного рабочего дерева с локальными изменениями отдельный идентификатор. [Идентификаторы Git и контрольные суммы архивов](provenance.json)

Получить исходники из этого комплекта можно из корня проекта.

```sh
out=$(mktemp -d "$PWD/tmp/retain-source.XXXXXXXX")
git bundle verify handoff/retain-2026-11-27/source.bundle
git clone -q -b retain-linux-amd64 handoff/retain-2026-11-27/source.bundle "$out/source"
git -C "$out/source" rev-parse HEAD
```

В четырёх локальных прогонах каждый план закрылся один раз. В ответе Kubernetes для прежнего UID сохранился финализатор другого компонента. Наблюдатель получил первую полную строку `released` через 220,773–223,329 мс от запуска вернувшегося процесса. Архив содержит исходные журналы, таблицу, скрипты пересчёта и проверенный diff стенда. [Материалы измерений](timing.zip)

Для независимого пересчёта достаточно Python 3.11 или новее. Команды используют созданный выше каталог.

```sh
python3 -I -B -m zipfile -e handoff/retain-2026-11-27/timing.zip "$out/timing"
(cd "$out/timing" && python3 -I -B conformance/releaseadmission/test-retain-times.py -v)
```
