# TargetSpec / Plan metadata — evidence Codex

`mutants-final/run.json` — окончательный pure-domain baseline под `-race`,
26 отрицательных Go overlays, команды/exit codes и хэши до/после.
Каждый мутант должен дать exit 1 с именем теста и semantic-диагностикой;
build/setup failures не засчитываются. Исходники не изменяются overlay-прогоном.

`mutants/` — первый такой же успешный прогон до дополнения комментариев
публичных констант и security fields. Это предыдущие hashes, не итоговая ревизия.
`checks.json` и `full-race.txt` — build, vet, gofmt и полный default race.
Default suite не запускает tagged admission/ambiguity и не обращается к k3s.

Повтор из корня репозитория:

```sh
GOCACHE=/tmp/diplom-resume-go-cache python3 -I handoff/CORE-PLAN-codex-2026-10-08-evidence/run-mutants.py --output /tmp/aprime-plan-fresh-evidence
```

Путь результатов должен быть новым. Go 1.27.1, Linux/amd64, WSL2.
Правила имени label/subdomain сверены с официальным `apimachinery` validator;
live Kubernetes conformance этого нового пакета не запускался.
Ни подписи, ни fresh/active binding, ни runtime mutation этот runner не доказывает.
