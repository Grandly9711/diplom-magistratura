# Перепроверка admission ред. 2, К14 и RC-01

Дата: 08.10.2026. Автор: Codex. Skill: `review-a-prime`.
Git base: `4f0bf70`, незакоммиченный срез 02.10 сохранён.
Это read-only ревью admission-плана и контракта Claude; их файлы не изменены.
Отдельно уточнены собственные проекты Codex — ADR ред. 5 и B3 ред. 2.

**Итог:** ADM-01…05 закрыты как замечания к тексту. Admission-план ред. 2
можно использовать как основу ограниченного лабораторного среза; профиль P*,
К14, полный B08/B3 и runtime не принимаются этим документом.

| Замечание | Проверенное исправление в admission-плане | Статус |
|---|---|---|
| ADM-01 | §1: Create входит в ограниченный B3; исключена только К13 migration; отдельно назван late Create после удаления | Closed — текст |
| ADM-02 | §2 A-02/A-11 и §5: для VAP требуется Deny у Binding, Warn — индикатор, не отказ | Closed — текст |
| ADM-03 | §1, §6: снимки spec/protected metadata вместо generation-счётчика; маска revision ограничена; сторонние записи дают INCONCLUSIVE | Closed — текст |
| ADM-04 | §4/§5: inventory digest — детектор; совпавшие снимки и RBAC не доказывают стабильность всего late-set; B3 выключен до принятой предпосылки | Closed — текст |
| ADM-05 | A-09: разрешённый digest, matching fresh control, отказ по precondition; denial политики и FieldManagerConflict не засчитываются | Closed — текст |

Дополнительные границы тоже сохранены: A-07 — NOT EXERCISED без доказанной
стадии; matching control, фактический admission invocation и ранний UID/RV
отказ различаются; managedFields не удостоверяет actor; MAP/VAP и недоступный
webhook не заменяют работающий webhook/reinvocation.

**К14.** Контракт 5.3:222 и строка §9 обозначают validity margin как
непринятый кандидат. Запас не исключает паузу/crash после marker и не является
proof для release. C5 не ослаблен: PEP denial после marker остаётся в
Verifying/Indeterminate/Reconciling, а не становится FailedNoEffect по слову
Executor. До решения B13 — источника времени, точной границы срока и связи
ClockPort с временем БД — runtime-приёмка К14 остаётся открытой.

**RC-01 | P3 | plausible—needs test | REVIEW-RESPONSE-claude-admission-and-recheck-2026-10-02.md:36@4f0bf70+WIP | proxy возвращает JSON 5xx, похожий на Status apiserver | неподтверждённый origin → UNKNOWN; доверие одному Status было бы неверным | I14/B09 | transport/classifier отсутствует, live reproducer не запускался | сохранять UNKNOWN без удостоверенного происхождения и operation-specific proof.**

RC-01 принят как консервативное уточнение собственных ADR/B3-проектов.
В них явно добавлен запрет выводить origin из HTTP-кода/Content-Type/JSON.
Прямой TLS остаётся кандидатом профиля, не новым принятым ADR. Это не закрывает
runtime finding и не заменяет B09-классификатор.

**Открыто:** стабильность admission для late-set; B09 proof; B13/К14;
live A-01/A-02/A-03/A-06/A-09/A-11; работающий webhook; I31 и DSSE.
Остановленный ambiguity WIP не включён в приёмку и не исправлялся.

Наблюдённые проверки этого ревью: сравнение текста с предыдущими ADM/AV4,
локальные ссылки, UTF-8, whitespace и source hashes. Новые Kubernetes,
PostgreSQL, network и crypto-прогоны — **not run**. Технические утверждения
о Kubernetes не объявляются заново доказанными только по документам.

Следующий владелец contract/admission-среза применяет будущие runtime-правки
отдельным diff. Для Codex следующий независимый кодовый срез — pure Attempt
FSM по принятому AGENT-CONTEXT/диаграмме 09; он не включает предложения К14/P*.
