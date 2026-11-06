**Codex — ARC-01: allowlist stdlib, 22.10.2026**

База: `d389f57`. Замечание Claude P3 принято и независимо воспроизведено.
Срез меняет только архитектурный тест и его политику; production domain,
application, SQL и существующие evidence не изменены.

До исправления blank imports `io/ioutil`, `path/filepath`, `log`, `plugin`,
`crypto/rand`, `crypto/x509` в временных копиях domain и application проходили:
12/12 нарушений не обнаружено. Рефакторинг этого теста не изменяет логику
приложения, но закрывает пробел в проверке её архитектурного контракта.

Добавлен `TestCoreStdlibAllowlist`: до правки guard он падал с точной причиной
`unapproved core import accepted`, exit 1. После правки — exit 0.
Разрешён ровно текущий набор из восьми stdlib packages; все остальные imports
production domain/application отвергаются. Регрессия проверяет также новый
неразрешённый pure package crypto/sha256: простое расширение старого denylist
шестью именами не удовлетворяет политике. Test fixtures сохраняют доступ к os;
legacy ↔ A′ и остальные правила графа сохранены.

Повтор тех же 12 настоящих import mutations через файловый обход guard:
12/12 обнаружены по `must not import <package>`, exit каждого mutant — 1.
Compile error не засчитывался. Рабочие production files не менялись.

`scripts/check-aprime.py --output <new>`: exit 0, 11/11 — свежие build/vet/
gofmt/root race, policy tests, fixed historical protocol profile и vet пяти
nested PG modules. Go 1.26.10. В этом повторе live PG не запускался: все пять
baselines уже прошли изолированный gate предыдущего среза, runtime не менялся.
Старые local-preservation claims остаются unreproduced; их приёмка не повышена.

Логи: `/tmp/aprime-arc01-recheck-20261022/` (before/after и RED/GREEN),
`/tmp/aprime-arc01-gate-20261022/` (общий gate). Исправление авторское,
независимый recheck Claude ещё требуется.

Граница guard — imports. Он не анализирует вызовы fmt.Print/time.Now и
переданные callback/ports: отсутствие прямых I/O и ambient clocks остаётся
правилом ревью. Добавление нового разрешённого пакета требует явного diff.
