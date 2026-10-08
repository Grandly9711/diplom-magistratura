# B08 admission: повтор Codex AL-01/AL-02

Срез `a9dedb465c42189c91662aa92552fa3541596a7701234d62afcecec8f96a1b7f`
независимо принят в лабораторном объёме. `recheck.json` требует baseline PASS,
semantic-падение обоих прежних контрпримеров, шести авторских мутантов,
неизменность reviewed sources и успешную очистку стенда.

`live/baseline.txt` — шесть живых тестов с raw requests/answers/snapshots;
остальные `live/*.txt` — восемь ожидаемо красных мутантов.
`offline.txt` — 13 сочетаний лабораторного status predicate.
`without-ambiguity.txt` — успешная сборка/офлайн-тест при замене ambiguity
на пустой пакет; это не приёмка ambiguity и не live-прогон без него.
Тело замены — `without-ambiguity-source.txt`.

`stand-manifest.txt` содержит версии, digest node image и identity нового
stand. `stand-down.txt` фиксирует удаление node, proxy и state directory.
Kubeconfig, сертификаты и ключи не копировались. Поиск private-key PEM,
client-key/certificate-data и Bearer token в этом evidence не дал совпадений.

Повтор с доступом к Docker и loopback:

```sh
python3 handoff/RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/run-recheck.py --output /tmp/aprime-admission-fresh-evidence
```

Wrapper сам создаёт и убирает новый стенд, существующие результаты не
перезаписывает. Профиль P*, runtime B09/Guard/PEP и полный B08 остаются
отдельными задачами. Подробный вердикт — в соседнем recheck-отчёте Codex.
