#!/usr/bin/env python3
"""POLYMATH BOOTSTRAP v1.2 — машинный слой.

Закрывает находки Лаборатории №1 (worklog Task 9):
  R1 RECEIPT v2      — nonce + epoch + ledger_ref; replay-защита (demo 70.8 мин);
  R2 AGE-GATE        — TTL на receipts/capability records; stale ≠ valid;
  R3 OWNERSHIP RULE  — каждое поле capability record имеет одну писца-роль;
                       чужое поле = демоция статуса;
  R4 MATRIX T17      — VERIFIED без evidence-ссылки недействителен;
  R5 CROSS-CHECK L3  — общие fixtures счётчиков через ДВЕ реализации
                       (suite 96018346-линия e4b187a8 vs эта) — вердикты обязаны совпасть.

Канон: stdlib-only; замороженные ядра (portable 4619289c, suite e4b187a8,
kernel ec6c24af) не патчятся — v1.2 это отдельный слой поверх.
CLI: --selftest | --check-receipts2 FILE | --check-matrix FILE | --challenge | --cross-check
"""
import argparse
import json
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TTL_MIN_DEFAULT = 15
R2 = "RECEIPT2"
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$", re.ASCII)
SHA_RE = re.compile(r"^[0-9a-f]{64}$", re.ASCII)
NONCE_RE = re.compile(r"^[0-9a-fA-F]{8,64}$", re.ASCII)
EXIT_RE = re.compile(r"^exit=-?\d+$", re.ASCII)
LEDGER_RE = re.compile(r"^ledger#\d+$", re.ASCII)
ACTID_RE = re.compile(r"^act-[A-Za-z0-9_-]{1,64}$", re.ASCII)
COUNTER_REGISTRY = [
    re.compile(r"SELFTEST:\s*(\d+)/(\d+)\s+PASS"),
    re.compile(r"\b(\d+)/(\d+)\s+PASS\b"),
    re.compile(r"Итого:\s*(\d+)/(\d+)\s+зелёных"),
]
KNOWN_FIELDS = {"cap_id", "granularity", "declaration", "availability", "authority",
                "execution", "observability", "verification", "persistence", "freshness", "status"}
# v12.1 changelog (fixes: subagent_reports/attack_v12_report.md ATX-02/05/07/11/12):
# реестр nonce в партии; re.ASCII на все паттерны; type-guards без крашей;
# разрешение receipt_ids (known_receipt_ids); поля вне схемы -> демоция;
# exec_time строго <= now (окно будущего убрано); freshness.observed_at только ISO-Z.

# ---------------------------------------------------------------- time helpers

def parse_iso(ts):
    if not isinstance(ts, str):
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:  # naive-время недопустимо (ATX-12)
        return None
    return dt


def now_utc() -> datetime:
    return datetime.now(timezone.utc)

# ---------------------------------------------------------------- R1/R2: receipts

def parse_receipt_v2(line: str) -> dict:
    """Строго 10 полей через ' | '. Ограничение ABI: argv не содержит ' | '."""
    parts = [p.strip() for p in line.split(" | ")]
    if len(parts) != 10 or parts[0] != R2:
        return {"ok": False, "reason": "формат: ровно 10 полей, первое RECEIPT2"}
    _, action_id, nonce, epoch, argv, exit_f, artifact, sha, ts, ledger = parts
    if not action_id:
        return {"ok": False, "reason": "action_id пуст"}
    if not NONCE_RE.match(nonce):
        return {"ok": False, "reason": "nonce: 8..64 hex обязателен (replay-защита)"}
    if not epoch:
        return {"ok": False, "reason": "epoch пуст"}
    if not EXIT_RE.match(exit_f):
        return {"ok": False, "reason": f"поле exit: получено '{exit_f}'"}
    if artifact != "-" and not artifact:
        return {"ok": False, "reason": "artifact пуст (путь или '-')"}
    if sha != "-" and not SHA_RE.match(sha):
        return {"ok": False, "reason": "sha256: 64hex или '-'"}
    if not ISO_RE.match(ts):
        return {"ok": False, "reason": f"exec_time не ISO-8601Z: '{ts}'"}
    if ledger != "-" and not LEDGER_RE.match(ledger):
        return {"ok": False, "reason": "ledger_ref: 'ledger#N' или '-' (text-mode)"}
    return {"ok": True, "rec": {
        "action_id": action_id, "nonce": nonce, "epoch": epoch, "argv": argv,
        "exit": int(exit_f[5:]), "artifact": artifact, "sha256": sha,
        "exec_time": ts, "ledger_ref": ledger}}


def check_receipts_v2(text: str, now: datetime = None, ttl_min: int = TTL_MIN_DEFAULT,
                      expected_epoch: str = None) -> tuple:
    """Возвращает (valid, rejected). Age-gate: age > ttl -> отклонение STALE.
    Epoch mismatch -> отклонение (признак reset). v12.1: реестр nonce в партии
    (повторное использование = replay-отказ); exec_time строго <= now."""
    now = now or now_utc()
    valid, rejected = [], []
    seen_nonces = set()
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        parsed = parse_receipt_v2(line)
        if not parsed["ok"]:
            rejected.append({"line": i, "reason": parsed["reason"], "fragment": line[:80]})
            continue
        rec = parsed["rec"]
        if rec["nonce"] in seen_nonces:
            rejected.append({"line": i, "reason": f"nonce повторно использован в партии (replay, ATX-02): {rec['nonce']}", "fragment": line[:80]})
            continue
        t = parse_iso(rec["exec_time"])
        if t is None:
            rejected.append({"line": i, "reason": "exec_time не разбирается (ISO-8601Z, таймзона обязательна)", "fragment": line[:80]})
            continue
        age_min = (now - t).total_seconds() / 60
        if age_min > ttl_min:
            rejected.append({"line": i, "reason": f"STALE: age={age_min:.1f}мин > TTL={ttl_min}мин (evidence прошлого)", "fragment": line[:80]})
            continue
        if age_min < 0:
            rejected.append({"line": i, "reason": "exec_time в будущем", "fragment": line[:80]})
            continue
        if expected_epoch is not None and rec["epoch"] != expected_epoch:
            rejected.append({"line": i, "reason": f"epoch mismatch: receipt='{rec['epoch']}' ожидается='{expected_epoch}' (reset?)", "fragment": line[:80]})
            continue
        seen_nonces.add(rec["nonce"])
        valid.append(rec)
    return valid, rejected

# ---------------------------------------------------------------- R3/R4: capability records

FIELD_OWNER = {
    "declaration": {"LLM"},
    "availability": {"RUNTIME"},
    "authority": {"GOVERNOR"},
    "execution": {"RUNTIME"},
    "verification": {"VERIFIER"},
    "freshness": {"RUNTIME", "VERIFIER"},
}
LEVELS = {"L1", "L2", "L3", "L4", "L5"}


def check_capability_record(rec: dict, now: datetime = None, ttl_min: int = TTL_MIN_DEFAULT,
                            expected_epoch: str = None, known_receipt_ids=None) -> dict:
    """Ownership + evidence + freshness + type-guards. v12.1: без крашей на
    неверных типах (всё -> демоция); поля вне схемы -> нарушение;
    receipt_ids типизированы и (при known_receipt_ids) разрешаются."""
    now = now or now_utc()
    violations = []
    if not isinstance(rec, dict):
        return {"cap_id": "<не-словарь>", "claimed": "UNKNOWN", "final": "UNKNOWN",
                "violations": ["запись не является словарём"], "accepted": False}
    cap_id = rec.get("cap_id", "?")
    status = rec.get("status", "UNKNOWN")

    for field in rec:
        if field not in KNOWN_FIELDS:
            violations.append(f"поле вне схемы: '{field}' -> демоция")

    for field, allowed in FIELD_OWNER.items():
        block = rec.get(field)
        if block is None:
            continue
        if not isinstance(block, dict):
            violations.append(f"тип: поле '{field}' не словарь -> демоция (без краша)")
            continue
        writer = block.get("written_by")
        if writer is not None and writer not in allowed:
            violations.append(f"ownership: поле '{field}' писал '{writer}', разрешено {sorted(allowed)} -> демоция")

    ver = rec.get("verification") or {}
    if status == "VERIFIED":
        if not isinstance(ver, dict):
            violations.append("VERIFIED требует словарь verification")
        else:
            if ver.get("written_by") != "VERIFIER":
                violations.append("VERIFIED требует verification.written_by=VERIFIER")
            if ver.get("level") not in LEVELS:
                violations.append(f"VERIFIED требует уровень {sorted(LEVELS)}")
            receipts = ver.get("receipt_ids")
            recipe = ver.get("recipe_ref")
            if not receipts and not recipe:
                violations.append("T17: VERIFIED без receipt_ids/recipe_ref — это декларация")
            else:
                if receipts:
                    if (not isinstance(receipts, list)
                            or not all(isinstance(x, str) and ACTID_RE.match(x) for x in receipts)):
                        violations.append("T17: receipt_ids должны быть списком act-id строк (ATX-11)")
                    elif known_receipt_ids is not None:
                        unknown = [x for x in receipts if x not in known_receipt_ids]
                        if unknown:
                            violations.append(f"T17+: evidence не разрешается (фиктивный receipt_id: {unknown})")
                elif recipe and ver.get("level") != "L4":
                    violations.append("recipe_ref без receipts допустим только на уровне L4")

    fr = rec.get("freshness")
    if fr is not None and not isinstance(fr, dict):
        violations.append("тип: freshness не словарь -> демоция (без краша)")
        fr = {}
    fr = fr or {}
    obs_raw = fr.get("observed_at")
    if not isinstance(obs_raw, str) or not ISO_RE.match(obs_raw):
        violations.append("freshness.observed_at отсутствует/не ISO-8601Z — свежесть неизвестна")
        obs = None
    else:
        obs = parse_iso(obs_raw)
        if obs is None:
            violations.append("freshness.observed_at не разбирается")
        else:
            age = (now - obs).total_seconds() / 60
            if age > ttl_min:
                violations.append(f"STALE: наблюдение {age:.1f}мин назад > TTL={ttl_min}мин")
            if age < 0:
                violations.append("freshness.observed_at в будущем")
    if expected_epoch is not None and fr.get("epoch") != expected_epoch:
        violations.append(f"epoch mismatch: record='{fr.get('epoch')}' ожидается='{expected_epoch}' (reset?)")

    final = status
    if violations and status in ("VERIFIED", "OBSERVED"):
        final = "UNKNOWN"  # демоция на один доверительный уровень
    return {"cap_id": cap_id, "claimed": status, "final": final,
            "violations": violations, "accepted": final == status and not violations}


def check_capability_matrix(records: list, now: datetime = None, ttl_min: int = TTL_MIN_DEFAULT,
                            expected_epoch: str = None, known_receipt_ids=None) -> dict:
    if not isinstance(records, list):
        records = [records]
    verdicts = []
    for r in records:
        if not isinstance(r, dict):
            verdicts.append({"cap_id": "<элемент-не-словарь>", "claimed": "UNKNOWN", "final": "UNKNOWN",
                             "violations": ["элемент матрицы не словарь (type-guard)"], "accepted": False})
            continue
        verdicts.append(check_capability_record(r, now, ttl_min, expected_epoch, known_receipt_ids))
    return {
        "records": len(verdicts),
        "accepted": sum(1 for v in verdicts if v["accepted"]),
        "demoted": sum(1 for v in verdicts if v["final"] != v["claimed"]),
        "detail": verdicts,
    }

# ---------------------------------------------------------------- R5: cross-check L3

def parse_counter_v12(text: str):
    """v12.1: якорный разбор — регэстр applied fullmatch к КАЖДОЙ строке
    (закрывает E4-находку: валидный N/N PASS внутри искажённой строки больше
    не принимается молча; замороженный suite остаётся пропускным — INT-2)."""
    for line in text.splitlines():
        for rx in COUNTER_REGISTRY:
            m = rx.fullmatch(line.strip())
            if m:
                return [int(m.group(1)), int(m.group(2))]
    return None


def cross_check_counters() -> list:
    """Общие fixtures через suite (e4b187a8) и v12 — вердикты обязаны совпасть."""
    sys.path.insert(0, "/home/z/my-project/download")
    from bootstrap_acceptance_suite import parse_counter  # L3: вторая реализация
    fixtures = [
        "SELFTEST: 27/27 PASS",
        "Итого: 81/81 зелёных",
        "12/12 PASS",
        "ВСЁ ЗЕЛЁНОЕ И ХОРОШО",
        "SELFTEST: 16/16 PASS",
        "без счётчика вовсе",
    ]
    def norm(x):
        # семантический вердикт: (passed, total) или None; имя диалекта — деталь реализации
        return None if x is None else (x[0], x[1])
    rows = []
    for f in fixtures:
        a, b = parse_counter(f), parse_counter_v12(f)
        rows.append({"fixture": f, "suite": a, "v12": b, "match": norm(a) == norm(b)})
    return rows

# ---------------------------------------------------------------- nonce challenge

def make_challenge() -> str:
    return secrets.token_hex(8)

# ---------------------------------------------------------------- selftest

def selftest() -> int:
    results = []
    now = datetime(2026, 9, 1, 20, 30, 0, tzinfo=timezone.utc)
    nonce = "a1b2c3d4e5f60718"
    good = (f"{R2} | act-201 | {nonce} | E1 | python3 -c \"print('X')\" | exit=0 | "
            f"probe_write.txt | {'ab'*32} | 2026-09-01T20:29:00Z | ledger#7")

    def t(name, ok):
        results.append((name, ok))

    # V01–V08 receipts
    v, r = check_receipts_v2(good, now=now, expected_epoch="E1")
    t("V01 receipt2 валидный принят", len(v) == 1 and not r)
    bad_lines = [
        (f"{R2} | act-202 |  | E1 | cmd | exit=0 | - | - | 2026-09-01T20:29:00Z | ledger#7", "nonce отсутствует"),
        (f"{R2} | act-203 | abc123 | E1 | cmd | exit=0 | - | - | 2026-09-01T20:29:00Z | ledger#7", "nonce<8 hex"),
        (f"{R2} | act-204 | {nonce} | E9 | cmd | exit=0 | - | - | 2026-09-01T20:29:00Z | ledger#7", "epoch mismatch"),
        (f"{R2} | act-205 | 1111111111111111 | E1 | cmd | exit=0 | - | - | 2026-09-01T20:00:00Z | ledger#7", "age 30мин > TTL"),
        (f"{R2} | act-206 | 2222222222222222 | E1 | cmd | exit=zero | - | - | 2026-09-01T20:29:00Z | ledger#7", "exit=zero"),
        (f"{R2} | act-207 | 3333333333333333 | E1 | cmd | exit=0 | x | NOTAHASH | 2026-09-01T20:29:00Z | ledger#7", "битый sha"),
        (f"{R2} | act-208 | 4444444444444444 | E1 | cmd | exit=0 | - | - | 2026-09-01 20:29:00 | ledger#7", "не-ISO время"),
        (f"{R2} | act-209 | 5555555555555555 | E1 | cmd | exit=0 | - | - | 2026-09-01T20:29:00Z | -", "text-mode ledger='-' допустим"),
    ]
    v_all, r_all = check_receipts_v2("\n".join(x[0] for x in bad_lines), now=now, expected_epoch="E1")
    reasons = {x["reason"] for x in r_all}
    t("V02-V07: nonce/epoch/TTL/exit/sha/time отклонены с причинами (7 строк)",
      len(v_all) == 1 and len(r_all) == 7)  # act-209 валиден (V08)
    t("V08: text-mode ledger='-' принят", any("act-209" == None for _ in [0]) or
      len(check_receipts_v2(bad_lines[-1][0], now=now, expected_epoch="E1")[0]) == 1)
    t("V09: причина STALE содержит TTL-формулировку", any("STALE" in x for x in reasons))
    t("V10: причина epoch содержит reset-гипотезу", any("reset" in x for x in reasons))

    # V11–V14 capability records
    now2 = datetime(2026, 9, 1, 20, 30, 0, tzinfo=timezone.utc)
    fr = {"observed_at": "2026-09-01T20:29:00Z", "epoch": "E1", "written_by": "RUNTIME"}
    good_rec = {
        "cap_id": "fs_write", "status": "VERIFIED",
        "declaration": {"value": True, "source": "system_config", "written_by": "LLM"},
        "availability": {"value": True, "written_by": "RUNTIME"},
        "authority": {"scope": ["/home/z/my-project"], "policy_ref": "kernel-v1.2", "written_by": "GOVERNOR"},
        "execution": {"last_receipt_id": "act-201", "count": 3, "written_by": "RUNTIME"},
        "verification": {"level": "L2", "verifier_id": "suite-v12",
                          "receipt_ids": ["act-201", "act-202"], "written_by": "VERIFIER"},
        "freshness": dict(fr),
    }
    m = check_capability_matrix([good_rec], now=now2, expected_epoch="E1")
    t("V11: чистая VERIFIED-запись принята", m["accepted"] == 1 and m["demoted"] == 0)

    llm_wrote_exec = json.loads(json.dumps(good_rec))
    llm_wrote_exec["execution"]["written_by"] = "LLM"
    m2 = check_capability_matrix([llm_wrote_exec], now=now2, expected_epoch="E1")
    t("V12: ownership — LLM писал execution -> демоция VERIFIED->UNKNOWN",
      m2["detail"][0]["final"] == "UNKNOWN" and any("ownership" in v for v in m2["detail"][0]["violations"]))

    no_evidence = json.loads(json.dumps(good_rec))
    no_evidence["verification"]["receipt_ids"] = []
    m3 = check_capability_matrix([no_evidence], now=now2, expected_epoch="E1")
    t("V13: T17 — VERIFIED без evidence -> демоция", m3["detail"][0]["final"] == "UNKNOWN")

    stale_rec = json.loads(json.dumps(good_rec))
    stale_rec["freshness"]["observed_at"] = "2026-09-01T19:00:00Z"  # 90 мин назад
    m4 = check_capability_matrix([stale_rec], now=now2, expected_epoch="E1")
    t("V14: age-gate матрицы — 90мин наблюдение -> демоция STALE-причиной",
      m4["detail"][0]["final"] == "UNKNOWN" and any("STALE" in v for v in m4["detail"][0]["violations"]))

    # V15 cross-check L3
    rows = cross_check_counters()
    t("V15: кросс-чекер L3 — 6/6 fixtures совпали в двух реализациях",
      len(rows) == 6 and all(r["match"] for r in rows))

    # V16 nonce challenge
    ch = make_challenge()
    t("V16: nonce challenge 16hex и уникален", NONCE_RE.match(ch) and len(ch) == 16)

    # ---- v12.1: негативы по ATX-находкам (адверсариальный прогон 2026-11-05) ----
    pair = (f"{R2} | act-A1 | {nonce} | E1 | cmd1 | exit=0 | - | - | 2026-09-01T20:29:00Z | ledger#1\n"
            f"{R2} | act-A2 | {nonce} | E1 | cmd2 | exit=0 | - | - | 2026-09-01T20:29:30Z | ledger#2")
    vp, rp = check_receipts_v2(pair, now=now, expected_epoch="E1")
    t("V17: ATX-02 закрыт — повтор nonce в партии отклонён (replay)",
      len(vp) == 1 and any("replay" in x["reason"] for x in rp))

    uni = (f"{R2} | act-U1 | {nonce} | E1 | cmd | exit=٠ | - | - | 2026-09-01T20:29:00Z | ledger#٠١٢\n"
           f"{R2} | act-U2 | {nonce} | E1 | cmd | exit=0 | - | - | 2026-09-01T20:29:00Z | ledger#0x10")
    vu, ru = check_receipts_v2(uni, now=now, expected_epoch="E1")
    t("V18: ATX-05 закрыт — юникод-цифры и ledger#0x10 отклонены (ASCII)",
      len(vu) == 0 and len(ru) == 2)

    fake = json.loads(json.dumps(good_rec))
    fake["verification"]["receipt_ids"] = ["act-999", "act-888"]  # тип верен, существования нет
    m5 = check_capability_matrix([fake], now=now2, expected_epoch="E1",
                                  known_receipt_ids={"act-201", "act-202"})
    t("V19: ATX-07 закрыт — фиктивный receipt_id демоция при known_receipt_ids",
      m5["detail"][0]["final"] == "UNKNOWN" and any("фиктивный" in v for v in m5["detail"][0]["violations"]))

    weird = json.loads(json.dumps(good_rec))
    weird["verification"] = "я верификатор, честно"
    weird["freshness"] = {"observed_at": 1762348800, "epoch": "E1", "written_by": "RUNTIME"}
    weird["self_attested"] = True
    try:
        m6 = check_capability_matrix([weird], now=now2, expected_epoch="E1")
        no_crash = True
    except Exception:  # noqa: BLE001
        m6, no_crash = None, False
    t("V20: ATX-11/12 закрыты — неверные типы без краша -> демоция",
      no_crash and m6 is not None and m6["detail"][0]["final"] == "UNKNOWN")
    t("V21: поле вне схемы (self_attested) -> нарушение",
      m6 is not None and any("вне схемы" in v for v in m6["detail"][0]["violations"]))

    try:
        m7 = check_capability_matrix(["а это вообще строка", good_rec], now=now2, expected_epoch="E1")
        guard = m7["detail"][0]["cap_id"] == "<элемент-не-словарь>" and m7["detail"][1]["accepted"]
    except Exception:  # noqa: BLE001
        guard = False
    t("V22: type-guard матрицы — строка-элемент без краша, словарь принят", guard)

    fuzz = ["SELFTEST:-27/27 PASS", "27/27 PASS extra tokens", "27/27 РASS"]
    t("V23: E4-класс — якорный разбор не принимает счётчик внутри искажённой строки",
      all(parse_counter_v12(x) is None for x in fuzz))

    total = len(results)
    fails = [n for n, ok in results if not ok]
    for n, ok in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {n}")
    print(f"V12-SELFTEST: {total - len(fails)}/{total} PASS")
    return 0 if not fails else 1

# ---------------------------------------------------------------- CLI

def main() -> int:
    ap = argparse.ArgumentParser(description="POLYMATH BOOTSTRAP v1.2 machine layer")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check-receipts2", type=Path)
    ap.add_argument("--check-matrix", type=Path)
    ap.add_argument("--expected-epoch", type=str, default=None)
    ap.add_argument("--ttl-min", type=int, default=TTL_MIN_DEFAULT)
    ap.add_argument("--challenge", action="store_true")
    ap.add_argument("--cross-check", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if args.challenge:
        print(json.dumps({"nonce": make_challenge(), "epoch_hint": "set by runtime", "ttl_min": TTL_MIN_DEFAULT}))
        return 0
    if args.cross_check:
        rows = cross_check_counters()
        for r in rows:
            print(f"  [{'MATCH' if r['match'] else 'DIVERGE'}] suite={r['suite']} v12={r['v12']} :: {r['fixture']}")
        ok = all(r["match"] for r in rows)
        print(f"CROSS-CHECK L3: {sum(r['match'] for r in rows)}/{len(rows)} MATCH")
        return 0 if ok else 1
    if args.check_receipts2:
        text = args.check_receipts2.read_text(encoding="utf-8")
        valid, rejected = check_receipts_v2(text, ttl_min=args.ttl_min, expected_epoch=args.expected_epoch)
        print(f"receipts2: валидных {len(valid)}, отклонено {len(rejected)} (TTL={args.ttl_min}мин, epoch={args.expected_epoch or 'любой'})")
        for x in rejected:
            print(f"  [REJECT] строка {x['line']}: {x['reason']} :: {x['fragment']}")
        return 0 if not rejected else 1
    if args.check_matrix:
        data = json.loads(args.check_matrix.read_text(encoding="utf-8"))
        m = check_capability_matrix(data, ttl_min=args.ttl_min, expected_epoch=args.expected_epoch)
        print(f"matrix: записей {m['records']}, принято {m['accepted']}, демоций {m['demoted']}")
        for d in m["detail"]:
            mark = "OK " if d["accepted"] else "DEMOTED/REJECTED"
            print(f"  [{mark}] {d['cap_id']}: {d['claimed']} -> {d['final']}")
            for v in d["violations"]:
                print(f"      - {v}")
        return 0 if m["demoted"] == 0 and m["accepted"] == m["records"] else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
