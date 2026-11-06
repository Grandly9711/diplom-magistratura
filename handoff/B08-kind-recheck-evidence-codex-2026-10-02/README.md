# B08-kind: evidence перепроверки KST-01/KST-02

См. [решение ревью](../REVIEW-codex-b08-kind-recheck-2026-10-02.md).

- `manifest.txt`, `up.txt`, `status.txt`: новый собственный kind на исправленной редакции.
- `live.txt` / `live.exit` (0): семь тестов с -race и 200 раундами каждого типа гонки.
- `source-before.sha256` / `source-after.sha256`: одинаковые hashes Go, scripts и контракта.
- `kst01.txt` / `kst01.exit` (0): воспроизводитель подтвердил down failure и сохранение state при отказе inventory.
- `shell.txt` / `shell.exit` (0): полный fake kind lifecycle-набор на принятых хэшах.
- `down.txt` / `down.exit` (0): свой proxy и кластер остановлены, state purged.
- `orphan-delete.txt` / `.exit` (0): после проверки и разрешения удалён прежний B08 fixture кластер aprime-b08k-437beb2a6d68.

Ключи, .env, kubeconfig и сертификаты не копировались. Evidence хранится вне state dirs.
PASS относится к этому fixture-пакету и Kubernetes v1.37.0; полный B08/B3 открыт.
