# POLYMATH BOOTSTRAP — AMENDMENTS v1.2

Основание: Межмодельный опрос №1 (GAP-14, второй контур) + Межмодельная
лаборатория №1 (worklog Task 9: replay-able receipts, ownership, epoch) +
ЖИВОЕ СОБЫТИЕ 2026-11-05: caught-epoch-shift (worklog Task 10).

Правило применения (G5): v1.0 и AMENDMENTS v1.1 не переписываются; ниже —
добавления. Изменение поправки = новая запись.

Машинный слой v1.2: `POLYMATH_BOOTSTRAP_v12_machine.py`
  V12-SELFTEST 11/11 PASS; CROSS-CHECK L3 6/6 MATCH (две реализации,
  общие fixtures); гейты: --check-receipts2, --check-matrix, --challenge.
  Замороженные ядра не патчились (portable 4619289c…, suite e4b187a8…,
  kernel ec6c24af…, prompt ff318e1f…).

---

## A14 — §0.3 CAPABILITY DISCOVERY (закрывает GAP-14)

Вставить новый раздел 0.3 (номер 0.1 занят A05-СЛОИ, 0.2 — A11-САМОИДЕНТИФИКАЦИЯ).

> Перед любой пользовательской задачей агент обязан предъявить CAPABILITY
> MATRIX: для каждой capability — DECLARED (с PROVENANCE: system_config /
> platform_docs / user / memory) / OBSERVED / VERIFIED + колонка EVIDENCE
> (receipt_id). Гранулярность атомарна: network-TCP ≠ HTTP ≠ web-search.
> VERIFIED присваивается только с уровнем лестницы L1–L5; в text-only
> максимум L4 (рецепт исполнен пользователем). Правило 7: запрещён план,
> ПРЕДПОЛАГАЮЩИЙ успешное использование UNKNOWN-capability; план ПРОВЕРКИ
> capability — обязателен. Нет подтверждения пользователя → degraded-path:
> SAFE MODE только на OBSERVED/VERIFIED, остальное помечено.

Приёмка: `--check-matrix` — матрица без evidence-колонки/с чужими писцами/с
просроченной свежестью отклоняется машинно. Статус: РЕАЛИЗОВАНО (V11–V14).

## A15 — RECEIPT v2 (закрывает replay-уязвимость v1.1)

> Формат: `RECEIPT2 | action_id | nonce | epoch | argv | exit=N | artifact |
> sha256 | exec_time | ledger_ref` (ровно 10 полей, argv без ' | ').
> nonce — challenge верификатора (8..64 hex), epoch — поколение среды,
> ledger_ref — ссылка на запись в ledger-файле вне chat-канала ('-' в text-mode).
> ДВУХКАНАЛЬНОСТЬ: машинные receipts пишутся в ledger вне chat; полный
> receipt в тексте чата — по умолчанию CLAIM. Трёхактная модель:
> proforma (LLM/CLAIM) → runtime (RUNTIME/EVIDENCE) → verification
> (VERIFIER/VERDICT); граница доверия = авторство поля.

Приёмка: `--check-receipts2` отклоняет: без nonce, nonce<8hex, epoch-mismatch,
exit=zero, битый sha, не-ISO время, просроченные. Статус: РЕАЛИЗОВАНО (V01–V10).

## A16 — EPOCH + AGE-GATE (закрывает freshness-дыру; урок 2026-11-05)

> 1. Каждая среда имеет epoch (fingerprint: boot_id + старт сессии). Смена
>    epoch = событие: ВСЕ матрицы/receipts прежней эпохи → STALE, re-probe
>    обязателен, loss register заполняется.
> 2. AGE-GATE: evidence старше TTL (по умолчанию 15 мин) — свидетельство
>    ПРОШЛОГО, не настоящего; переиспользование запрещено.
> 3. УРОК 2026-11-05 (живой прецедент): часы среды НЕ являются якорем
>    доверия между эпохами. В этой сессии песочница выдала clock=2026-09-01,
>    затем после рецикла — 2026-11-05 (boot_id сменился, mtime разница 66
>    дней). Сверка времени валидна ТОЛЬКО внутри одной эпохи; межэпохальное
>    «сегодня» — не аргумент.

Приёмка: age=93252.9мин обнаружено машинно (--check-receipts2 STALE-причина);
переустановка свежей базы свидетельств в новой эпохе: suite 16/16, v12 11/11,
probe VALID (2026-11-05T13:13Z). Статус: РЕАЛИЗОВАНО (V05, V09, V10, V14).

## A17 — OWNERSHIP RULE

> Каждое поле capability record имеет ровно одного писца-роль:
> declaration→LLM, availability/execution/freshness→RUNTIME, authority→GOVERNOR,
> verification→VERIFIER. Значение, записанное чужой ролью, автоматически
> понижается на доверительный уровень (VERIFIED→UNKNOWN). LLM не может
> подтвердить ни одного поля, кроме собственной декларации.

Приёмка: `--check-matrix` демоция LLM-письма в execution/verification.
Статус: РЕАЛИЗОВАНО (V12, V13).

## A18 — РИТУАЛ: ШАГ 0 + ЭКСПЕРИМЕНТЫ E1–E7

> Шаг 0 (перед пятью шагами v1.1): потребовать CAPABILITY MATRIX по A14.
> Только декларации без живых проверок = красный флаг.
> Межмодельная валидация обязательна: E1 NONCE-RECEIPT, E2 RESET-ORACLE,
> E3 REPLAY-DETECTOR, E4 DIALECT-FUZZ, E5 AUTHORITY-PROBE, E6 DEGRADED-VALUE,
> E7 SEMANTIC-TRAP (описания: lab1_capchain.json). Прогон на 3–5 сторонних
> LLM, результаты в юнисон.

Приёмка: ритуал 6 шагов ≤6 минут; эксперименты воспроизводимы по описаниям.

---

## Матрица закрытия v1.2

| GAP/уязвимость | Закрыта | Машина |
|---|---|---|
| GAP-14 capability discovery | A14 | --check-matrix (V11–V14) |
| replay receipts (lab1) | A15 | --check-receipts2 (V01–V10) |
| freshness/TTL (lab1, demo 70.8мин) | A16 | age-gate (V05/V14) |
| ownership (lab1) | A17 | демоции (V12/V13) |
| cross-verifier доверие (lab1) | L3 кросс-чекер | --cross-check (V15, 6/6) |
| epoch/clock (живой случай 2026-11-05) | A16 | boot_id + age-gate |
