# Evidence: release verifier, Codex, 06.11.2026

Авторское саморевью одного Codex, без независимой приёмки и общего аудита.
Проверяемый implementation commit:
`8ab6178c8b4a2721ea5eede68ffbcaa84a5de89d`.
Контракт и ограничения — в
[handoff](../HANDOFF-codex-release-verifier-2026-11-06.md).

| Материал | Значение |
|---|---|
| `binding-red.json`, `binding-disabled.go.snapshot` | Ранний RED нового инварианта: stub binding ошибочно принимает 18 чужих контекстов |
| `domain-version-red.json`, `domain-version-disabled.go.snapshot` | Дополнительный RED до включения binding domain/version: 2 ошибочных принятия |
| `root-run1/00.json`…`04.json`, `summary.json` | Команды Go version/build/vet/race/gofmt, exit codes и literal output в JSON; 33 packages PASS |
| `docker-run1/report.json`, `inputs/` | Первый Docker/OpenSSL protocol run, 28/28 |
| `mutants-run1/report.json`, `*.diff` | Первый semantic mutation run, 10/10 |
| `docker-run2/report.json`, `inputs/` | Итоговый protocol run на committed checker и runner с non-root precondition, 28/28 |
| `mutants-run2/report.json`, `*.diff` | Итоговые 10/10 named semantic failures на копиях committed Go sources; baseline PASS |
| `sources/`, `source-manifest.json` | Итоговые source snapshots и SHA-256 implementation/runner/dependency files |
| `packet-manifest.json` | SHA-256 всех файлов пакета, кроме самого manifest |

Ранние RED logs сохраняют свой исходный текст; окончательные воспроизводимые
мутанты содержат named subtest, original/mutant digest и unified diff относительно
закоммиченного Go source. Compile error не считается killed mutant. Unified diff
хранится буквально, включая blank context lines; только эти evidence `.diff`
исключены из проверки trailing whitespace в `.gitattributes`. Отдельное точечное
исключение сохраняет намеренный второй newline у `different-frozen-payload`:
удаление этой строки изменило бы проверяемые bytes. Public PEM включены явно;
общее правило игнорирования остальных `.pem` не менялось.

Точные команды воспроизведения (output должен отсутствовать):

```bash
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go build -buildvcs=false ./...
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go vet -buildvcs=false ./...
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -count=1 -json ./...
python3 -I -B conformance/releaseauth/check.py \
  --image golang:latest --output /tmp/release-new-protocol-run
python3 -I -B conformance/releaseauth/mutate.py \
  --image golang:latest --output /tmp/release-new-mutation-run
```

Root tests имеют один named SKIP: legacy Groovy runtime unavailable. Docker runs
собираются без module cache и сети; им достаточно source этого stdlib-only
checker и cached ordinary Debian `golang:latest`. По image ID это Go 1.27.3,
OpenSSL 3.5.7, Debian 13.7; exact image digest есть в report. Alpine не используется.
Все Docker commands содержат label своего run, cleanup=true наблюдается через
`docker ps`. Signing private keys, build cache и binary находились только в
disposable `/tmp` directory и удалены; сохранены лишь public key, payload,
envelope и policy fixtures. Публичные fixtures имеют историческое notAfter;
повторный run создаёт новые ключи и сроки. Это не долговременные разрешения.

`check.py` формирует PAE самостоятельно в Python, подписывает через OpenSSL и
передаёт Go checker только read-only public directory. У checker нет mount
signer, сети и root UID. Success oracle сверяет receipt digests и signed notAfter;
negative oracle требует exit 1, пустой stdout и ожидаемую причину отказа.
Это проверка локального executable, не live admission, dispatch или deployment.

SQL, Kubernetes и PostgreSQL этим срезом не менялись. Старые пакеты evidence не
редактировались. Historical gate, govulncheck и общий аудит не запускались.
