# Read-only ревью: PhysicalClusterID в контракте ред. 5.10

Дата: 15.10.2026. Рецензент: Codex; skill `review-a-prime`.
База `9129ace7a84f46bf5ff1dcafaee0b08676d491dc`.
Предмет — только три изменённые строки
[контракта Claude](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md): история редакций,
`target.clusterIdentity` (§2.1) и Placement (§7).
SHA-256 прочитанного файла:
`f249baef81b600533059dbf035f36a6ffebd5df0cac5dd6ef250bdc8cb2512b5`.
Контракт не редактировался. Diff сохранён в
[evidence](DISPATCH-GATE-MODEL-codex-2026-10-15-evidence/contract510-reviewed.diff).

Блокирующих замечаний в этом diff не найдено. Документально DGR-03 закрыт:

- Два адреса физического кластера должны разрешаться в одну устойчивую identity
  и Placement. Это соответствует parent gate из спецификации ред. 2 §2;
  отдельный gate по raw URL/endpoint fingerprint не допускается.
- Endpoint, полный удостоверенный roster и TLS-привязка проверяются отдельно;
  физическая identity не заменяет I06 и проверку Observe/MutateOwned сессий.
  Неизвестный endpoint и неоднозначная регистрация дают явный отказ.
- Смысл ControlDomain/CoordinationScope, C5, К15…К20 и самостоятельный
  admission epoch этим diff не изменяется. Новый endpoint не выдаёт новую
  область с пустой историей и не отменяет прежние late markers.

Проверка — `git diff` трёх строк против базы, сопоставление со спецификацией
gate/store §2, I06, ADR масштабирования и AR-06. `git diff --check` — exit 0.
Runtime registry, два реальных endpoints, CRD, SQL и TLS conformance **NOT RUN**.
Новая Go-модель проверяет только переданные PhysicalClusterID и не доказывает
правильность platform registration; это ограничение явно сохранено.

Остаётся ранее открытая реализация enrollment и канонического представления
стабильного `sha256:<hex>` physical identity. Хеш текущего roster или endpoint
не подходит как способ молча менять immutable cluster key при смене адресов;
это нужно закрепить в будущем registration/schema срезе до runtime.
Отсутствие найденных замечаний не доказывает отсутствие всех ошибок.

Следующий владелец контракта — Claude: может учесть это ревью при фиксации
ред. 5.10. Независимое ревью нового gate-кода Codex остаётся отдельным шагом;
эта запись его не заменяет.
