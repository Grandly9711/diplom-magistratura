Поправка HY-01, 26.10.2026. Отдельное дополнение; прежние packet/manifest не переписаны.

latest-run.json — run6, полный авторский повтор: 4 RED, 7 GREEN, 8 mutants,
4 установки и 111 регрессий, exit 0. Мутант pipeline_owner_only оставляет ровно
две trigger functions из ревью Claude без pg_temp и нарушает новый oracle.
current-gate.checks.json — current source gate3 11/11, Go 1.26.10.
raw-runs.tar.gz содержит run5 (ошибка порядка потоков тестового psql), run6
и gate3. raw-files.json задаёт SHA-256 каждого члена; все прочитаны из архива
и сверены, manifest.sha256 защищает этот новый packet.

Runtime stderr объединяется с stdout внутри контейнера: диагностика не
отбрасывается и предшествует SQLSTATE-маркеру. Batch installation сохраняет
раздельный stderr и ON_ERROR_STOP. Source hashes проверены против текущих
файлов при упаковке. SQL metadata не доказывает криптографию, TLS, PEP,
restore/failover или CI на GitHub. Независимая повторная приёмка ожидается.
