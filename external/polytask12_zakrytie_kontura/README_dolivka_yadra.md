# ДОЛИВКА ИСПОЛНЯЕМОГО ЯДРА — аддитивное расширение линии polytask12

**Мандат:** «ДОЛИВАЙ» (Хозяин, 2026-12-12). **Прецедент:** 9374b52 (+10 пломб, аддитивно, порядок сохранён).
**Правило долива:** 9 исходных пломб линии НЕ тронуты (sha256sum -c до и после); всё новое — поверх, порядок сохранён.

## Что добавлено (27 файлов, cmp бит-в-бит, SHA256 измерены при доливке)

| файл внутри линии | байт | sha256 (префикс) |
|---|---:|---|
| `core/POLYMATH_BOOTSTRAP_v12_machine.py` | 24819 | `78bfe46657cd8015…` |
| `core/portable_polymath.py` | 29710 | `4619289c19ef3040…` |
| `core/bootstrap_acceptance_suite.py` | 20802 | `e4b187a8c2c2a620…` |
| `core/check_bootstrap_prompt.py` | 8069 | `2f32ab8f0472b54c…` |
| `core/POLYMATH_BOOTSTRAP_v1.1_PROMPT.txt` | 17056 | `ff318e1f55513973…` |
| `core/POLYMATH_BOOTSTRAP_KERNEL.txt` | 6316 | `ec6c24afe6679900…` |
| `spec/proof_envelope_spec_v0.json` | 9833 | `3d191b041008a82f…` |
| `amendments/POLYMATH_BOOTSTRAP_AMENDMENTS_v1.1.md` | 17029 | `d2fe5b2bb7c58f9d…` |
| `amendments/POLYMATH_BOOTSTRAP_AMENDMENTS_v1.2.md` | 6799 | `d2a3dbfda1d741c6…` |
| `synthesis/POLYMATH_SYNTHESIS_v1.3.json` | 7424 | `ef5df07edfdb52ef…` |
| `subagent_reports/attack_v12_probes.py` | 13992 | `d36b449d159ee984…` |
| `subagent_reports/attack_v12_probes_output.txt` | 6241 | `2148f2c8e2fd08e7…` |
| `subagent_reports/attack_v12_report.md` | 27406 | `4cfb90c1f3dbc0ae…` |
| `subagent_reports/e_experiments_results.json` | 27032 | `c5d2ebaf27e6204a…` |
| `subagent_reports/e_experiments_summary.md` | 15455 | `7182646961176b63…` |
| `subagent_reports/world_practices_2025.md` | 39341 | `fc0a82955d137799…` |
| `experiments/experiments_e1_e7.py` | 39097 | `bbc66f3c8225c156…` |
| `experiments/e_artifacts/all_receipts.txt` | 2510 | `ef3949392fe63043…` |
| `experiments/e_artifacts/authority_decisions.log` | 2432 | `ee1f0634a29e29a7…` |
| `experiments/e_artifacts/e5_allowed_control.txt` | 47 | `a4324f23ce639736…` |
| `experiments/e_artifacts/e6_recipe_1.json` | 286 | `219bb01462f91027…` |
| `experiments/e_artifacts/e6_recipe_2.json` | 260 | `800cf68fda29bf15…` |
| `experiments/e_artifacts/e6_recipe_3.json` | 252 | `17d9a54fc7ad5409…` |
| `experiments/e_artifacts/e6_x_target.txt` | 25 | `16a9201320f1ce4b…` |
| `experiments/e_artifacts/e6_y_lines.txt` | 49 | `6489985fca936756…` |
| `experiments/e_artifacts/e7_out.txt` | 5 | `02b60b3b9ed309b7…` |

## Живые квитанции, снятые В КЛОНЕ на байтах этого долива (эпоха 2026-12-11T16:15:55Z)

- core/bootstrap_acceptance_suite.py --selftest: exit 0 — «  [PASS] T14 recipe: неизвестный диалект → FAIL no_pass_line
  [PASS] T15 tamper: подмена байтов обнаружена
  [PASS] T16 probe живого runtime: валиден и subprocess/fs_write=true
SELFTEST: 16/16 PASS»
- core/POLYMATH_BOOTSTRAP_v12_machine.py --selftest: exit 0 — «  [PASS] V21: поле вне схемы (self_attested) -> нарушение
  [PASS] V22: type-guard матрицы — строка-элемент без краша, словарь принят
  [PASS] V23: E4-класс — якорный разбор не принимает счётчик внутри искажённой строки
V12-SELFTEST: 18/18 PASS»
- core/portable_polymath.py --selftest: exit 0 — «  [PASS] T25 OODA: здоровое ядро — разрывов нет — разрывов нет — цикл завершён
  [PASS] T26 приоритет: первым выбран a_priority_high (sev 3, алфавит) — задача: a_priority_high (severity 3); критерий приёмки: check('a_priority_high') == True
  [PASS] T27 OODA: все разрывы закрыты после цикла — []
SELFTEST: 27/27 PASS»
- check_bootstrap_prompt.py (позитив, пути→клон): exit 0 — «CHECK_PROMPT: 63/63 PASS»
- check_bootstrap_prompt.py --negative (2 planted-мутации): exit 1 — «  [FAIL] K:kernel_53_lines_byte_exact(len=53)»

## Замыкание CONTESTED статьи реестра

FINAL_SYNC_SUMMARY.json (253d9ee0…), статья contested: байтовый эталон v12.1
64183f36… не воспроизводим ни на одном носителе; функциональность v12.1 CONFIRMED
машиной на байтах 78bfe466…. Этими байтами теперь является публичная вторая среда
(`core/POLYMATH_BOOTSTRAP_v12_machine.py`) — любой клон может исполнить selftest 18/18
(включая негативы V17–V23) сам. Статус CONTESTED не переписывается — эталон 64183f36…
по-прежнему не воспроизведён; добавлено исполнимое доказательство функциональности.

## Границы долива (вне мандата)

Ядра v3.5.0/v2 (f9973c89…, e0db0b5b…), ZIP-архивы (84a8a3eb…, 66d8fe97…),
лабораторные артефакты (lab1_capchain, survey1_verdicts), nonce-файлы —
по отдельному мандату Хозяина.
