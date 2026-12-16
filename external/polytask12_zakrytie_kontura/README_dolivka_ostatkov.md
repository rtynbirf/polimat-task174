# ДОЛИВКА ОСТАТКОВ ЯДРА — v3.5.0/v2, ZIP-архивы, лабы, nonce (аддитивно)

**Мандат:** «запускай фазу 2» (Хозяин, 2026-12-12) · ОПЕРПЛАН П+М, Фаза 2 · П2.1 · Task ID 22 (репо).
**Прецедент:** README_dolivka_yadra.md (Task ID 18) — 9 исходных пломб линии не тронуты, всё новое поверх.
**Пины границ долива** (из «Границы долива» Task 18) сошлись байт-в-байт.

## Что добавлено (11 файлов, пины сверены при доливке)

| файл внутри линии | байт | sha256 (префикс) | пин Task 18 |
|---|---:|---|---|
| `cores/ARCHIVARIUS_POLYMATH_v3.5.0.py` | 248351 | `f9973c89d687f4db…` | f9973c89… ✓ |
| `cores/ARCHIVARIUS_POLYMATH_v2.py` | 29256 | `e0db0b5b3d07691c…` | e0db0b5b… ✓ |
| `cores/verify_ARCHIVARIUS_v3.5.0.py` | 1134 | `72c2ab5efeded481…` | (верификатор цели) |
| `archives/POLYMATH_ARCHIVARIUS_CHAT_ALGORITHMS_2026-09-01.zip` | 72903 | `84a8a3eb2b7a4571…` | 84a8a3eb… ✓ |
| `archives/POLYMATH_CHAT_ALGORITHMS_ARCHIVE_2026-09-01.zip` | 4394627 | `66d8fe978f4e3a85…` | 66d8fe97… ✓ |
| `labs/lab1_capchain.json` | 13986 | `57fbdbbd83a38784…` | lab1_capchain ✓ |
| `labs/survey1_verdicts.json` | 12827 | `47ffc4ece41b9ce2…` | survey1_verdicts ✓ |
| `nonce/nonce-112b5610.txt` | — | `ba15bc0e1dd00b1e…` | nonce-файлы ✓ |
| `nonce/nonce-9fd0052d.txt` | — | `a9f83aaf3e50427c…` | nonce-файлы ✓ |
| `nonce/nonce-dc3e5d72.txt` | — | `c756ffc8da5aa261…` | nonce-файлы ✓ |
| `nonce/nonce-f6c5e5a0.txt` | — | `210056f8acab3122…` | nonce-файлы ✓ |

## П2.2 — спека v1 и prompt v2 (аддитивно поверх v0)

| файл | что это |
|---|---|
| `spec/proof_envelope_spec_v1.json` | формализация протокола репо: пломбы · CONTESTED · append-only · гейт «тихий skip»; v0 не тронут, его SPEC-OPEN пункты перенесены честно |
| `core/POLYMAT_BOOTSTRAP_v2_PROMPT.txt` | prompt v2, собран из спеки v1 (ЧАСТЬ 5: 5.1–5.5); байты v1.1 не тронуты |
| `README_dolivka_ostatkov.md` | этот документ — пломба долива остатков |

## Живые квитанции, снятые В КЛОНЕ на байтах этого долива ДО пуша

- ядро v2: `python3 cores/ARCHIVARIUS_POLYMATH_v2.py --selftest` — exit 0 — «SELFTEST: 45/45 PASS»
- верификатор v3.5.0 (cwd=cores): exit 0 — «INDEPENDENT VERIFY: PASS · TARGET SHA256:
  f9973c89d687f4db… · SELFTEST: 81/81 · PROCESS ISOLATION: PASS · TARGET IMMUTABILITY DURING TEST: PASS»
- чекер на prompt v2 (пути→клон, прецедент T15): «CHECK_PROMPT: 63/63 PASS»; негатив — мутации пойманы (семантика exit 1)
- ядро линии без деградации: suite 16/16 · machine 18/18 (негативы V21–V23) · portable 27/27 · чекер v1.1 63/63

## Третья среда

polytask12-kernel-verification.yml довит квитанции остатков до CI: шаги «v2 45/45»,
«верификатор 81/81», «чекер prompt v2 63/63 + негатив» — гоняются на каждый пуш линии.

## Границы (честно)

- IMPL-PORTABLE-PROOF (переносимый конверт) и цепочка конвертов — SPEC-OPEN,
  перенесены из v0 без молчаливого закрытия (proof_envelope_spec_v1.json · open_questions_v0_carried).
- CONTESTED-эталон 64183f36… не воспроизводим — статус не переписывался; долив добавляет
  байты v3.5.0/v2 как ещё одну среду фактов, не как переписывание статуса.
