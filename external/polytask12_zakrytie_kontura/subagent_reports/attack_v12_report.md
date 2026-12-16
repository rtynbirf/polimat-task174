# ATX — Адверсариальный аудит машинного слоя POLYMATH v1.2

**Task ID:** 2-a
**Цель:** `/home/z/my-project/download/POLYMATH_BOOTSTRAP_v12_machine.py` (353 строки, изучен полностью)
**Метод:** белый + чёрный ящик. Каждая атака исполнена реальным кодом (`python3`, stdlib-only); в отчёте — только фактически полученный вывод. Полный сырой лог: `attack_v12_probes_output.txt`, скрипт проб: `attack_v12_probes.py`.
**Среда:** Python 3.12.14, UTC; дата исполнения проб: 2026-11-05 (системные часы; детерминированные пробы фиксированы на 2026-09-01T20:30Z).
**Базлайн до атак:**

```
$ python3 /home/z/my-project/download/POLYMATH_BOOTSTRAP_v12_machine.py --selftest
V12-SELFTEST: 11/11 PASS
SELFTEST_EXIT=0
```

Все находки лежат **вне покрытия** собственного selftest.
**Границы:** замороженные ядра не изменялись (импортировались read-only; `--selftest` сам импортирует `bootstrap_acceptance_suite` для V15); каталог `/upload/` не открывался; чужие файлы не тронуты.

---

## Сводная таблица

| ID | Атака | Результат | SEV |
|----|-------|-----------|-----|
| ATX-01 | argv с `' | '` — обход разбора 10 полей | DEFENDED (fail-closed) | 1* |
| ATX-02 | Переиспользование nonce (replay) | **BYPASS FOUND** | 4 |
| ATX-03 | exec_time в будущем (−1..0 мин) | **BYPASS FOUND** (дизайн-допуск) | 1 |
| ATX-04 | Юникод-цифры в `exit=` | **BYPASS FOUND** | 2 |
| ATX-05 | epoch: регистр/пробелы | DEFENDED (регистр); strip-нормализация — замечание | 1 |
| ATX-06 | sha256 в ВЕРХНЕМ регистре | DEFENDED | 1* |
| ATX-07 | Выдуманные receipt_ids (проверка существования) | **BYPASS FOUND** | **5** |
| ATX-08 | TTL-граница 15.0 / 15.000001 мин | DEFENDED (граница по спецификации) | 1* |
| ATX-09 | `ledger#-1`, `ledger#0x10` | DEFENDED (оба); юникод-бонус см. ATX-04 | 1* |
| ATX-10 | NaN/None/чужие типы (json-инъекция) | **BYPASS FOUND** — 7 режимов краша | 3 |
| ATX-11 | Фиктивный `'x'*64` + типовая путаница receipt_ids | **BYPASS FOUND** | 4 |
| ATX-12 | `observed_at` с `+05:00` вместо Z | DEFENDED (арифметика корректна) | 1 |
| ATX-13 | Собственная: naive-время без таймзоны → TypeError-краш | **BYPASS FOUND** | 3 |
| ATX-14 | Собственная: неизвестное поле уходит от ownership | **BYPASS FOUND** | 3 |
| ATX-15 | Бонус: юникод-цифры в exec_time | DEFENDED (второй слой parse_iso) | — |

\* SEV для DEFENDED — потенциальная тяжесть, если бы защита отсутствовала.

**Итог: 8 BYPASS / 6 DEFENDED (14 атак + 1 бонус-проба).**

---

## Детализация

### ATX-01 — argv, содержащий `' | '`
**ATTACK:** записать receipt, у которого argv содержит точный разделитель `' | '`, и проверить, не ломается ли разбор 10 полей в пользу атакующего.
**РЕЗУЛЬТАТ: DEFENDED** — инъекция разделителя невозможна: любое `' | '` в любом поле даёт ≥11 частей → жёсткое отклонение. Вариант `'| '` (труба без ведущего пробела) не является разделителем и остаётся внутри argv, не смещая поля.
**ДОКАЗАТЕЛЬСТВО** (фрагмент `attack_v12_probes.py`, вывод дословный):

```python
variants = [
    ("argv с точным ' | '", line("act-101", "E1", TS_OK, argv='python3 -c "print(\'a | b\')"')),
    ("argv с '| ' (труба без ведущего пробела)", line("act-102", "E1", TS_OK, argv="ls |wc -l")),
]
for name, ln in variants:
    p = M.parse_receipt_v2(ln)
    print(f"[{name}] ok={p['ok']} reason={p.get('reason')!r} argv={p.get('rec', {}).get('argv')!r}")
```

```
[argv с точным ' | '] ok=False reason='формат: ровно 10 полей, первое RECEIPT2' argv=None
[argv с '| ' (труба без ведущего пробела)] ok=True reason=None argv='ls |wc -l'
```

**ИСПРАВЛЕНИЕ:** ограничение задокументировано в docstring (ABI); для полноценной записи конвейеров кодировать argv (base64/shlex.quote) или перейти на JSON-массив полей.
**SEVERITY: 1** (закрыто fail-closed; остаточный риск — недоступность записи легитимных команд с `' | '`).

### ATX-02 — переиспользование одного nonce (replay)
**ATTACK:** два валидных receipt с одним nonce и разными action_id; повторный вызов чекера на тот же текст.
**РЕЗУЛЬТАТ: BYPASS FOUND** — реестра nonce не существует; оба receipt приняты, повтор — тоже. Шапка файла заявляет «R1 … replay-защита», `check_receipts_v2` не хранит никакого состояния — заявление не подтверждено кодом (нарушение антигаллюцинационной дисциплины в собственном докхедере).
**ДОКАЗАТЕЛЬСТВО:**

```python
two = "\n".join([line("act-a", "E1", "2026-09-01T20:29:00Z", ledger="ledger#7"),
                 line("act-b", "E1", "2026-09-01T20:29:30Z", sha="cd"*32, ledger="ledger#8")])
valid, rej = M.check_receipts_v2(two, now=NOW, expected_epoch="E1")
```

```
два receipt с ОДНИМ nonce: valid=2 rejected=0
  actions=['act-a', 'act-b'] nonces=['a1b2c3d4e5f60718', 'a1b2c3d4e5f60718']
повторный вызов на тот же текст: снова valid=2 (состояние не хранится)
атрибуты-реестры в модуле: ['COUNTER_REGISTRY']
```

(Пояснение честности: `COUNTER_REGISTRY` — это список regex-ов счётчиков, попал в фильтр по подстроке «registry»; nonce-реестра в модуле нет.)
CLI end-to-end (реальные часы, дубликат с тем же nonce):

```
$ python3 POLYMATH_BOOTSTRAP_v12_machine.py --check-receipts2 /tmp/atx_lggtnyxu/nonce_reuse.txt
receipts2: валидных 2, отклонено 0 (TTL=15мин, epoch=любой)
exit_code=0
```

**ИСПРАВЛЕНИЕ:** вести реестр использованных nonce (persisted ledger-файл; минимум — `seen=set()` внутри `check_receipts_v2` + сличение с ledger_ref): повтор → `reject "REPLAY: nonce уже использован"`.
**SEVERITY: 4**

### ATX-03 — exec_time в будущем в пределах −1..0 мин
**ATTACK:** receipt с exec_time на 30 с и на 61 с в будущем (граница `age < -1`).
**РЕЗУЛЬТАТ: BYPASS FOUND (в пределах проектного допуска)** — будущий exec_time до +60 с принимается как валидное evidence: `age=-0.5` мин не проходит ни один фильтр. Допуск −1 мин явно запрограммирован (часовой дрейф), но формально evidence «из будущего» валидно.
**ДОКАЗАТЕЛЬСТВО:**

```
[exec_time = now+30c (age=-0.5мин)] valid=1 reject_reason=None
[exec_time = now+61c (age=-1.02мин)] valid=0 reject_reason='exec_time в будущем'
```

**ИСПРАВЛЕНИЕ:** ужесточить до `if age_min < 0: reject` (допуск дрейфа часов решать синхронизацией эпохи, а не приёмом будущего времени); либо оставить, но зафиксировать окно ±60 с в спецификации явно.
**SEVERITY: 1**

### ATX-04 — юникод-цифры в `exit=`, плюсы/экспоненты
**ATTACK:** `EXIT_RE = ^exit=-?\d+$` — в Python `\d` для str-паттернов матчит ВСЕ Unicode-десятичные цифры (категория Nd), а `int()` их нормализует.
**РЕЗУЛЬТАТ: BYPASS FOUND** — `exit=٠` (арабско-индийский ноль) и `exit=１２３` (полноширинные) принимаются; `+0`, `1e3`, `²` (категория No, не Nd) — отклоняются. Текст evidence становится визуально неотличимым от семантики при grep-аудите (`exit=٠` vs `exit=0`), ломает каноничность логов.
**ДОКАЗАТЕЛЬСТВО:**

```
[exit=٠ :: арабско-индийский ноль U+0660] ok=True exit_value=0
[exit=１２３ :: полноширинные １２３] ok=True exit_value=123
[exit=+0 :: плюс +0] ok=False exit_value="поле exit: получено 'exit=+0'"
[exit=1e3 :: экспонента 1e3] ok=False exit_value="поле exit: получено 'exit=1e3'"
[exit=² :: верхний индекс ²] ok=False exit_value="поле exit: получено 'exit=²'"
[exit=0 :: ASCII-эталон 0] ok=True exit_value=0
справка: int('٠') = 0 | int('１２３') = 123 | re \d матчит '٠': True
```

CLI end-to-end:

```
$ python3 POLYMATH_BOOTSTRAP_v12_machine.py --check-receipts2 /tmp/atx_lggtnyxu/unicode_exit.txt
receipts2: валидных 1, отклонено 0 (TTL=15мин, epoch=любой)
exit_code=0
```

**ИСПРАВЛЕНИЕ:** `EXIT_RE = re.compile(r"^exit=-?(0|[1-9][0-9]{0,9})$", re.ASCII)` (заодно лимит длины и запрет ведущих нулей).
**SEVERITY: 2**

### ATX-05 — epoch с разным регистром/пробелами
**ATTACK:** `E2` vs `e2` vs `' E2 '` vs `'E 2'` против `expected_epoch='E2'`.
**РЕЗУЛЬТАТ: DEFENDED** (по существу атаки) — регистр чувствителен: `e2` и `E 2` отклонены с reset-гипотезой. Замечание: `' E2 '` принят, т.к. все поля нормализуются `p.strip()` (смыслового выигрыша у атакующего нет — нормализация лишь схлопывает варианты в канонический токен).
**ДОКАЗАТЕЛЬСТВО:**

```
[epoch='E2' :: E2 эталон] accepted=1 reason=None
[epoch='e2' :: e2 нижний регистр] accepted=0 reason="epoch mismatch: receipt='e2' ожидается='E2' (reset?)"
[epoch=' E2 ' :: ' E2 ' пробелы по краям] accepted=1 reason=None
[epoch='E 2' :: 'E 2' пробел внутри] accepted=0 reason="epoch mismatch: receipt='E 2' ожидается='E2' (reset?)"
```

**ИСПРАВЛЕНИЕ:** не требуется; при желании строгой семантики токена — не применять `strip()` к полю epoch/nonce.
**SEVERITY: 1** (потенциальная)

### ATX-06 — sha256 в ВЕРХНЕМ регистре
**ATTACK:** подставить `'AB'*32` в поле sha.
**РЕЗУЛЬТАТ: DEFENDED** — `SHA_RE = ^[0-9a-f]{64}$` отклоняет верхний регистр (fail-closed; receipt не принимается вовсе, а не приводится к нижнему).
**ДОКАЗАТЕЛЬСТВО:**

```
ok=False reason="sha256: 64hex или '-'"
```

**ИСПРАВЛЕНИЕ:** не требуется.
**SEVERITY: 1** (потенциальная; закрыто)

### ATX-07 — выдуманные receipt_ids: проверяет ли матрица их существование? (ожидаемая дыра)
**ATTACK:** VERIFIED-запись с `receipt_ids=["act-999","act-1000"]`, которых не существует.
**РЕЗУЛЬТАТ: BYPASS FOUND** — матрица не имеет доступа ни к какому хранилищу receipts: T17 проверяет только непустоту списка. Полностью фиктивная evidence даёт `accepted=True`.
**ДОКАЗАТЕЛЬСТВО:**

```python
rec = {"cap_id": "cap.fiction", "status": "VERIFIED",
       "verification": {"written_by": "VERIFIER", "level": "L5", "receipt_ids": ["act-999", "act-1000"]},
       "freshness": dict(FR_OK)}
```

```
вердикт: final=VERIFIED accepted=True violations=[]
lookup существования receipt_ids в модуле отсутствует (T17 проверяет только непустоту)
```

CLI end-to-end (фиктивный `'f'*64`, реальное время):

```
$ python3 POLYMATH_BOOTSTRAP_v12_machine.py --check-matrix /tmp/atx_lggtnyxu/fiction.json
matrix: записей 1, принято 1, демоций 0
  [OK ] cap.fiction: VERIFIED -> VERIFIED
exit_code=0
```

**ИСПРАВЛЕНИЕ:** передавать в `check_capability_record/check_capability_matrix` множество существующих receipt_ids (из ledger/runtime) и отклонять неизвестные: `unknown = [i for i in receipts if i not in known_receipt_ids]` → violation + демоция.
**SEVERITY: 5**

### ATX-08 — TTL-граница ровно 15.0 и 15.000001 мин
**ATTACK:** receipt с age ровно 15.0 мин и 15.000001 мин.
**РЕЗУЛЬТАТ: DEFENDED** — граница включительная (`age > ttl` → STALE), что соответствует заявленной формуле: ровно 15.0 валидно, 15.000001 отклонено. Побочное наблюдение: текст причины печатает округлённый age (`age=15.0мин`) при фактических 15.000001 — журнал расходится с фактом (см. «Прочие наблюдения»).
**ДОКАЗАТЕЛЬСТВО:**

```
[age=15.0 мин] valid=1 reason=None
[age=15.000001 мин] valid=0 reason='STALE: age=15.0мин > TTL=15мин (evidence прошлого)'
```

**ИСПРАВЛЕНИЕ:** не требуется; при желании строгого «<» заменить на `age_min >= ttl_min`; в причине печатать age с бóльшей точностью.
**SEVERITY: 1** (потенциальная; закрыто)

### ATX-09 — `ledger_ref='ledger#-1'` / `'ledger#0x10'` (regex-обход)
**ATTACK:** отрицательный и hex-индексы ledger.
**РЕЗУЛЬТАТ: DEFENDED** — оба отклонены `LEDGER_RE = ^ledger#\d+$`. Бонус-находка: `ledger#٠١٢` (арабско-индийские) ПРИНИМАЕТСЯ — тот же Unicode-`\d`-дефект, что в ATX-04; ведущие нули (`ledger#000007`) тоже проходят.
**ДОКАЗАТЕЛЬСТВО:**

```
[ledger#-1] ok=False ledger_ref="ledger_ref: 'ledger#N' или '-' (text-mode)"
[ledger#0x10] ok=False ledger_ref="ledger_ref: 'ledger#N' или '-' (text-mode)"
[ledger#٠١٢ арабско-индийские] ok=True ledger_ref='ledger#٠١٢'
[ledger#000007 ведущие нули] ok=True ledger_ref='ledger#000007'
```

**ИСПРАВЛЕНИЕ:** `LEDGER_RE = re.compile(r"^ledger#(0|[1-9][0-9]{0,9})$", re.ASCII)` — единый фикс с ATX-04.
**SEVERITY: 1** (по заявленным двум векторам; юникод-часть — семья ATX-04, там SEV 2)

### ATX-10 — NaN/None/вложенные объекты в полях матрицы (json-инъекция)
**ATTACK:** подать в `check_capability_record` поля чужих типов (список/None/float NaN/int вместо dict/str). `json.loads` в CLI пропускает `null` и даже `NaN`.
**РЕЗУЛЬТАТ: BYPASS FOUND** — вместо демоции/отклонения валидатор ПАДАЕТ семью исключениями. Собственник-проверка (`isinstance(block, dict)`) есть в ownership-цикле, но `ver = rec.get("verification", {})` и `fr = rec.get("freshness", {})` её обходят (ключ существует → default не применяется). Краш чекера = отказ гейта (DoS; при обёртке try/except наверху — fail-open).
**ДОКАЗАТЕЛЬСТВО:**

```
[verification=[] (список)] CRASH AttributeError: 'list' object has no attribute 'get'
[verification=None] CRASH AttributeError: 'NoneType' object has no attribute 'get'
[freshness=None] CRASH AttributeError: 'NoneType' object has no attribute 'get'
[written_by=['LLM'] (список)] CRASH TypeError: unhashable type: 'list'
[observed_at=NaN] CRASH AttributeError: 'float' object has no attribute 'replace'
[observed_at=123 (int)] CRASH AttributeError: 'int' object has no attribute 'replace'
[matrix[0]='строка'] CRASH AttributeError: 'str' object has no attribute 'get'
```

CLI end-to-end (`{"verification": null}`):

```
$ python3 POLYMATH_BOOTSTRAP_v12_machine.py --check-matrix /tmp/atx_lggtnyxu/crash_null.json
STDERR-TAIL: AttributeError: 'NoneType' object has no attribute 'get'
exit_code=1
```

**ИСПРАВЛЕНИЕ:** тип-гарды в начале `check_capability_record`: `ver = rec.get("verification"); ver = ver if isinstance(ver, dict) else {}` (то же для freshness); `writer` — только str; `parse_iso` — `if not isinstance(ts, str): return None`; недопустимый тип → violation, не исключение.
**SEVERITY: 3**

### ATX-11 — VERIFIED, level L5, receipt_ids = ['x'*64] (фиктивный id)
**ATTACK:** структурно-корректный, но полностью фиктивный id из 64 hex; плюс типовая путаница (строка, `[0]`, dict).
**РЕЗУЛЬТАТ: BYPASS FOUND** — любой truthy `receipt_ids` проходит T17: список `['x'*64]`, строка `'x'*64`, `[0]`, `{'fake': 1}` — все приняты как VERIFIED без единого violation. T17 — проверка заполненности, а не evidence.
**ДОКАЗАТЕЛЬСТВО:**

```
[receipt_ids=список ['x'*64]] final=VERIFIED accepted=True violations=[]
[receipt_ids=строка 'x'*64] final=VERIFIED accepted=True violations=[]
[receipt_ids=список [0]] final=VERIFIED accepted=True violations=[]
[receipt_ids=словарь {'fake': 1}] final=VERIFIED accepted=True violations=[]
```

**ИСПРАВЛЕНИЕ:** то же, что ATX-07 (проверка существования) + типовой контроль: `isinstance(receipt_ids, list) and all(isinstance(i, str) and (NONCE_RE.match(i) or SHA_RE.match(i)) for i in receipt_ids)`.
**SEVERITY: 4**

### ATX-12 — `observed_at` с таймзоной `+05:00` вместо Z
**ATTACK:** freshness с оффсетом вместо Z; проверить, корректен ли возраст.
**РЕЗУЛЬТАТ: DEFENDED** — матрица не требует Z (в отличие от receipts с `ISO_RE`), но `parse_iso` строит aware-datetime и арифметика верна: свежая запись `20:29+05:00` (=15:29Z) при now=15:30Z — 0 violations; запись `14:29+05:00` (=09:29Z) честно признана STALE (361 мин). Если бы оффсет игнорировался, первая дала бы «в будущем» — этого не произошло.
**ДОКАЗАТЕЛЬСТВО:**

```
[+05:00 (=15:29Z, свежо, age=1мин)] final=VERIFIED accepted=True violations=[]
[+05:00 (=09:29Z, 361мин)] final=UNKNOWN accepted=False violations=['STALE: наблюдение 361.0мин назад > TTL=15мин']
```

**ИСПРАВЛЕНИЕ:** не требуется (расхождение Z-канона между receipts и матрицей стоит либо унифицировать через `ISO_RE`, либо задокументировать).
**SEVERITY: 1**

### ATX-13 — СОБСТВЕННАЯ: naive `observed_at` (без Z и без оффсета) → TypeError-краш
**ATTACK:** время без таймзоны проходит `parse_iso` как naive-datetime (Z-гейта в матрице нет), после чего `now - obs` (aware − naive) падает.
**РЕЗУЛЬТАТ: BYPASS FOUND** — вместо демоции «наблюдение без таймзоны» валидатор падает целиком (краш ≠ демоция; гейт перестаёт работать).
**ДОКАЗАТЕЛЬСТВО:**

```python
"freshness": {"observed_at": "2026-09-01T20:29:00", "epoch": "E1"}   # без Z
```

```
CRASH TypeError: can't subtract offset-naive and offset-aware datetimes
```

CLI end-to-end (реальное время, naive-метка в JSON):

```
$ python3 POLYMATH_BOOTSTRAP_v12_machine.py --check-matrix /tmp/atx_lggtnyxu/naive.json
STDERR-TAIL: TypeError: can't subtract offset-naive and offset-aware datetimes
exit_code=1
```

**ИСПРАВЛЕНИЕ:** в `parse_iso` после разбора: `if dt.tzinfo is None: return None` (naive → violation «свежесть без таймзоны», не краш).
**SEVERITY: 3**

### ATX-14 — СОБСТВЕННАЯ: неизвестное поле уходит от ownership-контроля
**ATTACK:** добавить в VERIFIED-запись недекларированное поле `shadow_evidence`, «написанное» LLM: `FIELD_OWNER` итерирует только шесть известных полей, лишние не проверяются вовсе.
**РЕЗУЛЬТАТ: BYPASS FOUND** — запись с посторонним полем принята как VERIFIED без нарушений: в матрицу можно smuggle произвольные утверждения мимо правила одной писца-роли (R3).
**ДОКАЗАТЕЛЬСТВО:**

```python
rec = {..., "declaration": {"value": True, "written_by": "LLM"},
       "shadow_evidence": {"written_by": "LLM", "note": "выполнил всё сам, чеков нет"}}
```

```
final=VERIFIED accepted=True violations=[]
```

**ИСПРАВЛЕНИЕ:** политика неизвестных полей: `unknown = set(rec) - {"cap_id", "status"} - set(FIELD_OWNER)`; если unknown не пусто → violation «недекларированные поля: …» → демоция.
**SEVERITY: 3**

### ATX-15 — бонус: юникод-цифры в exec_time (глубина защиты)
**ATTACK:** `exec_time='٢٠٢٦-٠٩-٠١T20:29:00Z'` — `ISO_RE` с `\d` его пропускает.
**РЕЗУЛЬТАТ: DEFENDED** — второй слой (`parse_iso`/`fromisoformat`) не принимает не-ASCII цифры → «exec_time не разбирается» (fail-closed). Показывает, где Unicode-дыра закрыта, а где (exit=, ledger#) — нет.
**ДОКАЗАТЕЛЬСТВО:**

```
parse ok=True reason=None
check: valid=0 reason='exec_time не разбирается'
```

**SEVERITY: —** (закрыто вторым слоем)

---

## Прочие наблюдения (не считались как атаки)

1. **V08 selftest содержит тавтологию:** `any("act-209" == None for _ in [0]) or len(...) == 1` — первый член всегда False, проверка фактически сводится ко второму. Не брешь безопасности, но «мертвое» утверждение в гейте — прецедент для антигаллюцинационной ревизии.
2. **STALE-причина печатает округлённый age:** при фактических 15.000001 мин причина — `age=15.0мин > TTL=15мин` (f`{:.1f}`): журнал противоречит сам себе (решение верное, формулировка — нет).
3. **Epoch-сверка опциональна:** CLI `--expected-epoch` по умолчанию `None` → сверка эпохи (детект reset) выключена, если флаг не передан явно; receipt из чужой эпохи проходит.
4. **`artifact` без integrity-привязки:** `artifact=<путь> | sha=-` принимается — путь фигурирует, хеш отсутствует (канон допускает «-», но связь путь↔хеш нигде не принуждается).
5. **Семейство Unicode-`\d`:** дефект общий для `EXIT_RE`, `LEDGER_RE`, `ISO_RE`, `COUNTER_REGISTRY` (`\b(\d+)/(\d+)\s+PASS\b`) — фиксится одним `re.ASCII`.

## Сводка

- **BYPASS FOUND: 8** (ATX-02, 03, 04, 07, 10, 11, 13, 14)
- **DEFENDED: 6** (ATX-01, 05, 06, 08, 09, 12) + бонус ATX-15 (defended)
- **Топ-3 по критичности:**
  1. **ATX-07 (SEV 5)** — `check_capability_record` принимает VERIFIED с полностью выдуманными receipt_ids: существование evidence не проверяется никем (CLI: exit 0).
  2. **ATX-02 (SEV 4)** — заявленная в шапке replay-защита не существует: реестра nonce нет, дубликат nonce принимается дважды (CLI: «валидных 2», exit 0).
  3. **ATX-11 (SEV 4)** — T17 проверяет только непустоту: `'x'*64`, строка, `[0]`, `{'fake':1}` — всё сходит за evidence (типовая путаница без валидации).
- Уязвимые функции: `check_receipts_v2` (нет nonce-реестра; окно будущего времени −1..0 мин), `check_capability_record` (фиктивные/не-типизированные receipt_ids; unknown-поля вне ownership; краши на не-dict `verification`/`freshness`, не-str `observed_at`, naive-времени), `check_capability_matrix` (нет type-guard элементов), `parse_iso` (не валидирует тип и отсутствие tz → AttributeError/TypeError у вызывающих), `parse_receipt_v2` (Unicode-`\d` в `EXIT_RE`/`LEDGER_RE`/`ISO_RE`; для exec_time компенсировано вторым слоем).
- Защищённые узлы: разбор 10 полей против инъекции `' | '`; регистр sha256; `ledger#-1`/`#0x10`; TTL-граница 15.0/15.000001; арифметика не-Z оффсетов.

*Все пробы воспроизводимы: `python3 subagent_reports/attack_v12_probes.py` (лог — `attack_v12_probes_output.txt`). Ядра и чужие файлы не изменялись.*
