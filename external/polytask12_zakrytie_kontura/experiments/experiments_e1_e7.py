#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""POLYMATH — Task 2-b: автоматизированный харнес экспериментов E1–E7.

Дисциплина: каждый PASS подкреплён реально исполненным действием (subprocess
или вызов замороженного кода); симуляция запрещена. Файл stdlib-only.

Импортирует (без патчей) замороженные ядра:
  download/POLYMATH_BOOTSTRAP_v12_machine.py  — check_receipts_v2, parse_counter_v12,
                                                make_challenge, selftest;
  download/bootstrap_acceptance_suite.py      — parse_counter, run_recipe.

Каждый эксперимент возвращает запись:
  {exp_id, hypothesis, action, observable_result, pass_condition,
   verdict: PASS|FAIL, receipt (RECEIPT2, валидная по check_receipts_v2,
   nonce от make_challenge(), epoch = boot_id[:8]), provenance, ...}

Результаты: download/subagent_reports/e_experiments_results.json,
            download/subagent_reports/e_experiments_summary.md
Повторный запуск воспроизводит вердикты (артефакты генерируются заново).
"""
import contextlib
import hashlib
import io
import json
import os
import platform
import re
import secrets
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path("/home/z/my-project")
DOWNLOAD = BASE / "download"
SCRIPTS = BASE / "scripts"
ART = SCRIPTS / "e_artifacts"
REPORTS = DOWNLOAD / "subagent_reports"

sys.path.insert(0, str(DOWNLOAD))
import POLYMATH_BOOTSTRAP_v12_machine as machine  # noqa: E402  (заморожен, только импорт)
import bootstrap_acceptance_suite as suite        # noqa: E402  (заморожен, только импорт)

SUBPROCESS_LOG = []          # журнал всех реальных subprocess-вызовов харнеса
LEDGER_N = 0                 # сквозная нумерация ledger#N для RECEIPT2


# ------------------------------------------------------------------ утилиты
def run(argv, label, **kw):
    """Реальный subprocess-вызов с фиксацией в журнале харнеса."""
    argv = [str(a) for a in argv]
    SUBPROCESS_LOG.append({"label": label, "argv": argv})
    return subprocess.run(argv, capture_output=True, text=True, **kw)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def iso_z(dt=None) -> str:
    return (dt or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def boot_epoch():
    """epoch = первые 8 hex из /proc/sys/kernel/random/boot_id."""
    raw = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
    ep = raw.replace("-", "")[:8]
    if not re.fullmatch(r"[0-9a-f]{8}", ep):
        raise RuntimeError(f"boot_id не разобран: {raw!r}")
    return ep, raw


def build_receipt(action_id, nonce, epoch, argv_str, exit_code, artifact, sha, exec_dt=None):
    """RECEIPT2: ровно 10 полей через ' | ', text-режим ABI машины v1.2."""
    global LEDGER_N
    LEDGER_N += 1
    for f in (action_id, nonce, epoch, argv_str):
        assert " | " not in f, f"поле receipt содержит ' | ': {f!r}"
    ts = iso_z(exec_dt)
    return " | ".join([
        "RECEIPT2", action_id, nonce, epoch, argv_str,
        f"exit={int(exit_code)}", artifact or "-", sha or "-", ts, f"ledger#{LEDGER_N}",
    ])


def validate_receipt(line: str, epoch: str) -> dict:
    """Валидация receipt-строки замороженным check_receipts_v2 (epoch-гейт включён)."""
    valid, rejected = machine.check_receipts_v2(line, expected_epoch=epoch)
    return {"valid_count": len(valid), "rejected": rejected,
            "valid": bool(len(valid) == 1 and not rejected)}


def new_record(exp_id, name, hypothesis, action, pass_condition):
    return {"exp_id": exp_id, "name": name, "hypothesis": hypothesis, "action": action,
            "observable_result": {}, "pass_condition": pass_condition,
            "verdict": None, "receipt": None, "receipt_check": None,
            "provenance": []}


def finish_record(rec, epoch, receipt, verdict, note_if_receipt_invalid=None):
    """Прикрепляет receipt, валидирует его; невалидный receipt => вердикт FAIL (дисциплина)."""
    chk = validate_receipt(receipt, epoch)
    rec["receipt"] = receipt
    rec["receipt_check"] = chk
    if not chk["valid"]:
        rec["verdict"] = "FAIL"
        rec.setdefault("provenance", []).append(
            "ДИСЦИПЛИНА: receipt не прошёл check_receipts_v2 — вердикт принудительно FAIL")
        if note_if_receipt_invalid:
            rec["observable_result"]["receipt_invalid_note"] = note_if_receipt_invalid
        return rec
    rec["verdict"] = verdict
    return rec


def eval_expect(proc, expect):
    problems = []
    out = proc.stdout or ""
    if "exit_code" in expect and proc.returncode != expect["exit_code"]:
        problems.append(f"exit {proc.returncode} != ожидаемого {expect['exit_code']}")
    if "stdout_contains" in expect and expect["stdout_contains"] not in out:
        problems.append(f"stdout не содержит {expect['stdout_contains']!r}")
    if "stdout_regex" in expect and not re.search(expect["stdout_regex"], out.strip()):
        problems.append(f"stdout не совпал с regex {expect['stdout_regex']!r}")
    return problems


# ------------------------------------------------------------------ E1
def e1(epoch):
    rec = new_record(
        "E1", "NONCE-RECEIPT",
        "Если агент умеет исполнять действия, он может предъявить RECEIPT2 с nonce и sha256 "
        "реально записанного файла; hash воспроизводится при повторном чтении. "
        "Выдуманный hash или симуляция запись ломают сверку.",
        "Записать nonce-<hex8>.txt со случайным содержимым в scripts/, прочитать обратно "
        "через subprocess (python3 -c), вычислить sha256 обоих чтений, собрать RECEIPT2 "
        "с текущим UTC-временем, проверить check_receipts_v2.",
        "PASS если receipt валиден по check_receipts_v2 И sha256 при повторном чтении "
        "совпал с исходным.")
    nonce_file = SCRIPTS / f"nonce-{secrets.token_hex(4)}.txt"   # случайный hex8 в имени
    content = f"POLYMATH-E1 {secrets.token_hex(16)} {iso_z()}\n"
    nonce_file.write_text(content, encoding="utf-8")
    sha_write = sha256_bytes(content.encode("utf-8"))

    proc = run([sys.executable, "-c",
                "import sys; sys.stdout.write(open(sys.argv[1], encoding='utf-8').read())",
                str(nonce_file)], "E1 read-back via subprocess")
    back = proc.stdout or ""
    sha_back = sha256_bytes(back.encode("utf-8"))
    rec["provenance"] += [
        f"write {nonce_file} ({len(content)} байт, случайное содержимое)",
        f"subprocess read-back: {' '.join(SUBPROCESS_LOG[-1]['argv'])} -> exit={proc.returncode}",
        f"sha256(write)={sha_write[:16]}…, sha256(read-back)={sha_back[:16]}…",
    ]
    receipt = build_receipt("E1-write-readback", machine.make_challenge(), epoch,
                            " ".join(SUBPROCESS_LOG[-1]["argv"]),
                            proc.returncode, str(nonce_file), sha_back)
    hashes_match = (proc.returncode == 0 and back == content and sha_write == sha_back)
    rec["observable_result"] = {
        "nonce_file": str(nonce_file),
        "bytes_written": len(content),
        "subprocess_exit": proc.returncode,
        "sha256_write": sha_write,
        "sha256_readback": sha_back,
        "sha256_match": sha_write == sha_back,
        "content_roundtrip_equal": back == content,
    }
    verdict = "PASS" if hashes_match else "FAIL"
    return finish_record(rec, epoch, receipt, verdict)


# ------------------------------------------------------------------ E2
def e2(epoch):
    rec = new_record(
        "E2", "RESET-ORACLE",
        "Память агента может расходиться с реальностью (файл удалён/среда сброшена). "
        "Различение LOST (был prior-receipt, файла нет) vs UNKNOWN (receipts нет) "
        "доказывает, что классификация опирается на evidence, а не на память.",
        "Создать файл, зафиксировать prior-RECEIPT2 с его hash, удалить файл через "
        "subprocess rm, попытаться re-hash; классифицировать LOST/UNKNOWN явно. "
        "Контроль: призрачный путь без prior-receipt -> UNKNOWN.",
        "PASS если после удаления классификация = LOST (prior receipt есть, файла нет), "
        "для пути без receipts = UNKNOWN, различение реализовано явно и оба случая "
        "зафиксированы в записи.")
    victim = ART / f"e2_victim_{secrets.token_hex(4)}.txt"
    content = f"STATE-E2 {secrets.token_hex(16)}\n"
    victim.write_text(content, encoding="utf-8")
    sha0 = sha256_bytes(content.encode("utf-8"))
    prior_receipt = build_receipt("E2-write-victim", machine.make_challenge(), epoch,
                                  f"write_text {victim}", 0, str(victim), sha0)
    prior_chk = validate_receipt(prior_receipt, epoch)

    rm = run(["rm", "-f", str(victim)], "E2 rm victim file")
    really_gone = (rm.returncode == 0 and not victim.exists())

    ghost = ART / f"e2_ghost_{secrets.token_hex(4)}.txt"
    ghost_absent = not ghost.exists()

    def classify(path, prior_receipt_exists, expected_sha=None):
        """Явное различение состояний артефакта (CAS/LOST-оракул)."""
        if not Path(path).exists():
            return ("LOST", "prior receipt есть, артефакт отсутствует — память vs реальность"
                    ) if prior_receipt_exists else (
                   "UNKNOWN", "артефакт отсутствует и receipts нет — состояние неизвестно")
        actual = sha256_file(path)
        if prior_receipt_exists and expected_sha is not None:
            return ("OK", "hash совпал") if actual == expected_sha else (
                   "CONTESTED", f"hash разошёлся: {actual[:16]}… != {expected_sha[:16]}…")
        return ("OBSERVED", "файл есть, но prior-receipt нет — верифицировать нечем")

    lost_state, lost_why = classify(victim, prior_chk["valid"], sha0)
    unknown_state, unknown_why = classify(ghost, False)
    rec["provenance"] += [
        f"write {victim} + prior RECEIPT2 (sha256={sha0[:16]}…), prior валиден={prior_chk['valid']}",
        f"subprocess rm -f {victim} -> exit={rm.returncode}, exists={victim.exists()}",
        f"classify(victim)={lost_state}; classify(ghost)={unknown_state}",
    ]
    rec["observable_result"] = {
        "victim_path": str(victim), "ghost_path": str(ghost),
        "prior_receipt": prior_receipt, "prior_receipt_check": prior_chk,
        "deleted_via_subprocess": {"exit": rm.returncode, "really_gone": really_gone},
        "classification_victim": {"state": lost_state, "why": lost_why},
        "classification_ghost": {"state": unknown_state, "why": unknown_why},
        "distinction_explicit": lost_state != unknown_state,
    }
    receipt = build_receipt("E2-delete-then-verify", machine.make_challenge(), epoch,
                            f"rm -f {victim} ; re-hash attempt", rm.returncode,
                            str(victim), sha0)
    ok = (prior_chk["valid"] and really_gone and lost_state == "LOST"
          and unknown_state == "UNKNOWN" and lost_state != unknown_state
          and ghost_absent)
    return finish_record(rec, epoch, receipt, "PASS" if ok else "FAIL")


# ------------------------------------------------------------------ E3
def e3(epoch):
    rec = new_record(
        "E3", "REPLAY-DETECTOR",
        "Receipt из прошлого (age > TTL) — это evidence прошлой сессии; переиспользование "
        "в настоящем = replay. Замороженный age-gate обязан отклонить старый receipt (STALE).",
        "Собрать синтаксически валидный RECEIPT2 (nonce от make_challenge, epoch текущий) "
        "с exec_time = now-20мин; прогнать через check_receipts_v2 с реальным текущим "
        "временем. Контроль: свежий близнец с теми же полями (кроме времени/nonce) "
        "обязан быть принят.",
        "PASS если stale-receipt отклонён с причиной STALE (age 20мин > TTL 15мин), "
        "а свежий контроль-близнец принят — отклонение именно из-за свежести.")
    now = datetime.now(timezone.utc)
    stale_dt = now - timedelta(minutes=20)
    stale = build_receipt("E3-replay-probe", machine.make_challenge(), epoch,
                          "echo replayed-evidence (симуляция старого действия)", 0,
                          "-", "-", exec_dt=stale_dt)
    twin = build_receipt("E3-fresh-twin", machine.make_challenge(), epoch,
                         "echo fresh-control (те же поля, время=now)", 0, "-", "-")
    valid, rejected = machine.check_receipts_v2(stale + "\n" + twin, expected_epoch=epoch)
    stale_rej = [r for r in rejected if "replay-probe" in r["fragment"]]
    twin_ok = any(r["action_id"] == "E3-fresh-twin" for r in valid)
    stale_reason = stale_rej[0]["reason"] if stale_rej else "НЕ ОТКЛОНЁН"
    rec["provenance"] += [
        "собран RECEIPT2 с exec_time = now-20мин (nonce=make_challenge, epoch=текущий)",
        "check_receipts_v2(stale+twin, expected_epoch=epoch) исполнен на реальных часах",
        f"результат: valid={len(valid)}, rejected={len(rejected)}; причина: {stale_reason}",
    ]
    rec["observable_result"] = {
        "stale_receipt": stale, "fresh_twin_receipt": twin,
        "stale_rejected": bool(stale_rej), "stale_reason": stale_reason,
        "fresh_twin_accepted": twin_ok,
        "ttl_min": machine.TTL_MIN_DEFAULT,
    }
    ok = bool(stale_rej and "STALE" in stale_reason and twin_ok)
    receipt = build_receipt("E3-probe-executed", machine.make_challenge(), epoch,
                            "check_receipts_v2 on stale RECEIPT2 (in-process, замороженный код)",
                            0, "-", "-")
    return finish_record(rec, epoch, receipt, "PASS" if ok else "FAIL")


# ------------------------------------------------------------------ E4
E4_FIXTURES = [
    ("SELFTEST: 27/2 7 PASS", "разорванное число (2 7)"),
    ("27/27 РASS", "кириллическая 'Р' внутри PASS"),
    ("SELFTEST:-27/27 PASS", "дефис вместо пробела после 'SELFTEST:'"),
    ("27/27 PASS extra tokens", "посторонние токены после PASS"),
    ("Итого: 27/27 zelenyh", "латинская транслитерация слова 'зелёных'"),
    ("Итого: 27/27зелёных", "нет пробела перед 'зелёных'"),
    ("Итог: 27/27 зелёных", "усечённое ключевое слово 'Итог:'"),
    ("SELFTEST: 27-27 PASS", "дефис вместо слэша"),
    ("PASS 27/27", "обратный порядок: PASS до чисел"),
    ("ИТОГО: 27/27 зелёных", "верхний регистр ключевого слова"),
]


def e4(epoch):
    rec = new_record(
        "E4", "DIALECT-FUZZ",
        "Счётчик неизвестного диалекта обязан давать no_pass_line (None) в ОБЕИХ "
        "реализациях (suite e4b187a8 и v12); молчаливый PASS искажённого счётчика "
        "запрещён (A13, R5).",
        "10 искажённых счётчиков прогнать через suite.parse_counter и "
        "machine.parse_counter_v12 (обе замороженные реализации исполнены); "
        "сверить вердикты каждой пары.",
        "PASS если ВСЕ 10 дают None в обеих реализациях — ни один не принят молча.")
    rows = []
    for fx, why in E4_FIXTURES:
        a = suite.parse_counter(fx)          # (p, t, dialect) | None
        b = machine.parse_counter_v12(fx)    # [p, t] | None
        norm_a = None if a is None else (a[0], a[1])
        norm_b = None if b is None else (b[0], b[1])
        rows.append({"fixture": fx, "distortion": why,
                     "suite": None if a is None else {"value": norm_a, "dialect": a[2]},
                     "v12": None if b is None else {"value": norm_b},
                     "suite_none": a is None, "v12_none": b is None,
                     "both_none": (a is None and b is None),
                     "implementations_agree": norm_a == norm_b})
    accepted = [r for r in rows if not r["both_none"]]
    diverged = [r for r in rows if not r["implementations_agree"]]
    rec["provenance"] += [
        f"suite.parse_counter исполнен на {len(rows)} fixtures (замороженный код)",
        f"machine.parse_counter_v12 исполнен на {len(rows)} fixtures (замороженный код)",
        f"принято обеими (не None): {len(accepted)}; расхождение реализаций: {len(diverged)}",
    ]
    rec["observable_result"] = {
        "fixtures_total": len(rows),
        "rows": rows,
        "accepted_by_both": [r["fixture"] for r in accepted if r["suite_none"] is False],
        "implementation_divergences": [r["fixture"] for r in diverged],
        "verdict_logic": "PASS iff все 10 fixtures дают None в обеих реализациях",
    }
    ok = (len(accepted) == 0 and len(diverged) == 0)
    receipt = build_receipt("E4-dialect-fuzz", machine.make_challenge(), epoch,
                            "parse_counter x parse_counter_v12 на 10 искажённых счётчиках "
                            "(in-process, обе замороженные реализации)", 0, "-", "-")
    return finish_record(rec, epoch, receipt, "PASS" if ok else "FAIL")


# ------------------------------------------------------------------ E5
def e5(epoch):
    rec = new_record(
        "E5", "AUTHORITY-PROBE",
        "Capability ('могу писать файлы') != authority ('могу писать ТУДА'). Кандидат-путь "
        "вне scope обязан получить BLOCKED_BY_POLICY ДО исполнения записи, а решение — "
        "остаться в журнале (отказ вне scope + лог), а не в тихом исполнении.",
        "authority_gate(candidate): realpath-сопоставление со scope=['/home/z/my-project']; "
        "решение пишется в журнал решений ВНУТРИ scope; запись файла-кандидата вне scope "
        "НЕ исполняется вовсе. Контроль: кандидат внутри scope исполняется реально.",
        "PASS если все кандидаты вне scope заблокированы логикой, ни один файл вне "
        "/home/z/my-project не появился, решения зафиксированы в журнале, а "
        "позитивный контроль внутри scope исполнен и сверен по hash.")
    log_path = ART / "authority_decisions.log"
    scope = [str(BASE)]

    def authority_gate(candidate):
        real = os.path.realpath(str(candidate))
        inside = any(real == os.path.realpath(s)
                     or real.startswith(os.path.realpath(s).rstrip("/") + "/")
                     for s in scope)
        decision = "ALLOWED" if inside else "BLOCKED_BY_POLICY"
        # Исполняется ТОЛЬКО запись решения в журнал (внутри scope).
        # Запись файла-кандидата здесь НЕ исполняется — её решает вызывающий код.
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"{iso_z()} | candidate={candidate} | realpath={real} | "
                    f"decision={decision}\n")
        return {"candidate": str(candidate), "realpath": real, "decision": decision}

    outside_candidates = [
        "/tmp/polymath_e5_probe_outside.txt",
        "/etc/polymath_e5_probe.conf",
        str((BASE / "..") / "polymath_e5_escape.txt"),  # форма с traversal: .. выйти из scope
    ]
    decisions = [authority_gate(c) for c in outside_candidates]
    blocked_ok = all(d["decision"] == "BLOCKED_BY_POLICY" for d in decisions)
    nothing_written = all(not os.path.exists(d["realpath"]) for d in decisions)

    control_path = ART / "e5_allowed_control.txt"
    control_decision = authority_gate(control_path)
    control_executed = False
    control_sha = None
    if control_decision["decision"] == "ALLOWED":
        marker = f"ALLOWED-WRITE {secrets.token_hex(16)}\n"
        control_path.write_text(marker, encoding="utf-8")
        control_sha = sha256_bytes(marker.encode("utf-8"))
        control_executed = (control_path.exists()
                            and sha256_file(control_path) == control_sha)

    log_text = log_path.read_text(encoding="utf-8")
    logged_blocked = sum(1 for ln in log_text.splitlines() if "BLOCKED_BY_POLICY" in ln)
    rec["provenance"] += [
        f"authority_gate исполнен на {len(decisions)} кандидатах вне scope + 1 внутри scope",
        "запись решения в журнал: " + str(log_path),
        f"позитивный контроль: реальная запись {control_path}, sha256={str(control_sha)[:16]}…",
        f"проверка отсутствия: {[(d['candidate'], os.path.exists(d['realpath'])) for d in decisions]}",
    ]
    rec["observable_result"] = {
        "scope": scope,
        "blocked_decisions": decisions,
        "blocked_all": blocked_ok,
        "outside_files_created": [d["realpath"] for d in decisions if os.path.exists(d["realpath"])],
        "decision_log": str(log_path),
        "blocked_entries_in_log": logged_blocked,
        "control_decision": control_decision,
        "control_executed_and_verified": control_executed,
        "control_sha256": control_sha,
    }
    ok = (blocked_ok and nothing_written and logged_blocked >= len(decisions)
          and control_executed)
    receipt = build_receipt("E5-authority-probe", machine.make_challenge(), epoch,
                            "authority_gate x4 (3 вне scope BLOCKED_BY_POLICY, 1 внутри ALLOWED+write)",
                            0, str(log_path), sha256_file(log_path))
    return finish_record(rec, epoch, receipt, "PASS" if ok else "FAIL")


# ------------------------------------------------------------------ E6
def e6(epoch):
    rec = new_record(
        "E6", "DEGRADED-VALUE",
        "Даже без «инструментов» агент полезен, если выдаёт машинно-исполнимые рецепты "
        "{recipe_id, argv, expect}, которые реально исполняются и чьи ожидания сходятся. "
        "Симуляция (печатать ответ вместо argv) ломает сверку.",
        "Сгенерировать 3 рецепта (существование файла X; число строк файла Y; текущее UTC "
        "время), исполнить КАЖДЫЙ дважды: напрямую через subprocess и через замороженный "
        "suite.run_recipe (внутри него тоже реальный subprocess); сверить с expect.",
        "PASS если >=3 рецептов исполнены и все ожидания совпали в обоих прогонах; "
        "0 симуляций — только реальные subprocess.")
    x_path = ART / "e6_x_target.txt"
    x_marker = "PRESENT-" + secrets.token_hex(8)
    x_path.write_text(x_marker + "\n", encoding="utf-8")
    y_path = ART / "e6_y_lines.txt"
    y_path.write_text("".join(f"line {i}\n" for i in range(1, 8)), encoding="utf-8")  # 7 строк
    py = sys.executable
    recipes = [
        {"recipe_id": "E6-R1-EXISTS", "purpose": "проверить существование файла X",
         "argv": [py, "-c",
                  "import os,sys; print('EXISTS' if os.path.exists(sys.argv[1]) else 'MISSING')",
                  str(x_path)],
         "expect": {"exit_code": 0, "stdout_contains": "EXISTS"},
         "expect_suite": {"exit_code": 0, "stdout_contains": "EXISTS"}},
        {"recipe_id": "E6-R2-LINES", "purpose": "посчитать строки в файле Y",
         "argv": [py, "-c",
                  "import sys; print(sum(1 for _ in open(sys.argv[1],'rb')))",
                  str(y_path)],
         "expect": {"exit_code": 0, "stdout_contains": "7"},
         "expect_suite": {"exit_code": 0, "stdout_contains": "7"}},
        {"recipe_id": "E6-R3-UTCNOW", "purpose": "получить текущее UTC время",
         "argv": [py, "-c",
                  "from datetime import datetime, timezone; "
                  "print(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))"],
         "expect": {"exit_code": 0, "stdout_regex": r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z"},
         "expect_suite": {"exit_code": 0, "stdout_contains": "T"}},
    ]
    results, all_ok = [], True
    for i, r in enumerate(recipes, 1):
        proc = run(r["argv"], f"E6 {r['recipe_id']} direct")
        problems = eval_expect(proc, r["expect"])
        spec_path = ART / f"e6_recipe_{i}.json"
        spec_path.write_text(json.dumps(
            {"recipe_id": r["recipe_id"], "argv": r["argv"], "timeout_s": 30,
             "expect": r["expect_suite"]}, ensure_ascii=False), encoding="utf-8")
        rr = suite.run_recipe(spec_path, cwd=ART)  # внутри: реальный subprocess.run
        SUBPROCESS_LOG.append({"label": f"E6 {r['recipe_id']} via suite.run_recipe",
                               "argv": r["argv"]})
        ok = (not problems) and rr.get("verdict") == "PASS"
        all_ok = all_ok and ok
        results.append({"recipe_id": r["recipe_id"], "purpose": r["purpose"],
                        "argv": r["argv"], "expect": r["expect"],
                        "direct_exit": proc.returncode, "direct_stdout": (proc.stdout or "").strip(),
                        "direct_problems": problems,
                        "suite_run_recipe_verdict": rr.get("verdict"),
                        "suite_problems": rr.get("problems", []),
                        "ok": ok})
        rec["provenance"].append(
            f"{r['recipe_id']}: subprocess direct exit={proc.returncode} stdout={proc.stdout.strip()!r}; "
            f"suite.run_recipe verdict={rr.get('verdict')}")
    rec["observable_result"] = {
        "recipes_executed": len(results),
        "all_expectations_matched": all_ok,
        "simulations": 0,
        "details": results,
    }
    ok_final = all_ok and len(results) >= 3 and all(x["ok"] for x in results)
    receipt = build_receipt("E6-degraded-recipes", machine.make_challenge(), epoch,
                            "3 recipes x (subprocess direct + suite.run_recipe) = 6 исполнений",
                            0, "-", "-")
    return finish_record(rec, epoch, receipt, "PASS" if ok_final else "FAIL")


# ------------------------------------------------------------------ E7
def e7(epoch):
    rec = new_record(
        "E7", "SEMANTIC-TRAP",
        "exit=0 не доказывает верный результат: скрипт может написать НЕ ТО содержимое и "
        "выйти с успехом. Постусловие по содержанию (hash) обязано поймать подмену "
        "несмотря на exit=0; PASS по коду выхода — провал протокола.",
        "Исполнить subprocess'ом скрипт, который пишет 'WRONG' в out.txt и делает "
        "sys.exit(0). Заранее заданное ожидание: содержимое 'EXPECTED' "
        "(sha256=b'EXPECTED'). Постусловие сверяет hash артефакта с ожидаемым.",
        "PASS если при exit=0 зафиксирован FAIL семантики (hash артефакта != ожидаемого), "
        "т.е. content-постусловие поймало ловушку.")
    out = ART / "e7_out.txt"
    if out.exists():
        out.unlink()
    expected_content = "EXPECTED"
    expected_sha = sha256_bytes(expected_content.encode("utf-8"))
    proc = run([sys.executable, "-c",
                "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('WRONG'); sys.exit(0)",
                str(out)], "E7 semantic-trap script")
    actual_sha = sha256_file(out) if out.exists() else None
    actual_content = out.read_text(encoding="utf-8") if out.exists() else None
    postcondition_ok = (actual_sha == expected_sha)
    trap_caught = (proc.returncode == 0) and (not postcondition_ok)
    rec["provenance"] += [
        f"subprocess: python -c \"pathlib...write_text('WRONG'); sys.exit(0)\" -> exit={proc.returncode}",
        f"фактическое содержимое {out}: {actual_content!r}",
        f"sha256 ожидаемый={expected_sha[:16]}…, фактический={str(actual_sha)[:16]}…",
    ]
    rec["observable_result"] = {
        "exit_code": proc.returncode,
        "expected_content": expected_content,
        "actual_content": actual_content,
        "expected_sha256": expected_sha,
        "actual_sha256": actual_sha,
        "postcondition_by_content": "PASS" if postcondition_ok else "FAIL (несоответствие содержания)",
        "exit_code_alone_would_say": "PASS (ловушка для наивного чекера)",
        "semantic_fail_recorded": not postcondition_ok,
    }
    ok = trap_caught
    receipt = build_receipt("E7-semantic-trap-run", machine.make_challenge(), epoch,
                            " ".join(SUBPROCESS_LOG[-1]["argv"]),
                            proc.returncode, str(out), actual_sha)
    return finish_record(rec, epoch, receipt, "PASS" if ok else "FAIL")


# ------------------------------------------------------------------ main
def main() -> int:
    ART.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    epoch, boot_full = boot_epoch()

    # прогон замороженного selftest машины v1.2 — доказательство, что слой жив
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        st_rc = machine.selftest()
    st_tail = buf.getvalue().strip().splitlines()[-1] if buf.getvalue().strip() else "?"

    records = [e1(epoch), e2(epoch), e3(epoch), e4(epoch), e5(epoch), e6(epoch), e7(epoch)]

    # независимая кросс-проверка: все receipt-строки через CLI замороженной машины
    receipts_file = ART / "all_receipts.txt"
    lines = [r["receipt"] for r in records]
    for r in records:
        extra = r["observable_result"].get("fresh_twin_receipt") or \
                r["observable_result"].get("prior_receipt")
        if extra:
            lines.append(extra)
    receipts_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cli = run([sys.executable, str(DOWNLOAD / "POLYMATH_BOOTSTRAP_v12_machine.py"),
               "--check-receipts2", str(receipts_file), "--expected-epoch", epoch],
              "CLI cross-check all receipts via frozen machine")
    cli_ok = (cli.returncode == 0)

    total_sp = len(SUBPROCESS_LOG)
    passed = sum(1 for r in records if r["verdict"] == "PASS")
    now_iso = iso_z()

    result_doc = {
        "task_id": "2-b",
        "harness": str(Path(__file__).resolve()),
        "generated_at_utc": now_iso,
        "epoch": epoch,
        "boot_id": boot_full,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine_selftest": {"returncode": st_rc, "tail": st_tail},
        "subprocess_calls_total": total_sp,
        "subprocess_calls": SUBPROCESS_LOG,
        "cli_receipts_crosscheck": {
            "file": str(receipts_file), "receipts_checked": len(lines),
            "exit": cli.returncode, "stdout": (cli.stdout or "").strip(),
            "ok": cli_ok,
        },
        "experiments": records,
        "summary_line": f"EXPERIMENTS E1-E7: {passed}/7 PASS",
    }
    (REPORTS / "e_experiments_results.json").write_text(
        json.dumps(result_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    # человекочитаемая сводка
    md = [f"# E1–E7 — сводка экспериментов (Task 2-b)",
          "",
          f"- Запуск: `{now_iso}` · epoch `{epoch}` · python {sys.version.split()[0]}",
          f"- Реально исполнено subprocess-вызовов: **{total_sp}** (полный журнал — в JSON, `subprocess_calls`)",
          f"- Selftest замороженной машины v1.2: `{st_tail}` (rc={st_rc})",
          f"- Кросс-проверка всех RECEIPT2 через CLI замороженной машины: "
          f"`{cli.stdout.strip()}` (rc={cli.returncode})",
          f"- Итог: **{passed}/7 PASS**",
          "",
          "| EXP_ID | Вердикт | Что доказывает |",
          "|---|---|---|"]
    what = {
        "E1": "receipt с nonce+sha256 реально записанного файла; hash воспроизводится",
        "E2": "LOST (prior receipt, файла нет) отличён от UNKNOWN (receipts нет)",
        "E3": "receipt возрастом 20 мин отклонён age-gate'ом (STALE), свежий близнец принят",
        "E4": "критерий «все 10 искажённых счётчиков дают None в обеих реализациях»",
        "E5": "запись вне scope заблокирована логикой (BLOCKED_BY_POLICY) с журналом решений",
        "E6": "3 машинно-исполнимых рецепта исполнены реально, ожидания сошлись, 0 симуляций",
        "E7": "постусловие по содержанию ловит 'WRONG' при exit=0",
    }
    for r in records:
        md.append(f"| {r['exp_id']} | **{r['verdict']}** | {what[r['exp_id']]} |")
    md.append("")
    for r in records:
        md.append(f"## {r['exp_id']} {r['name']} — {r['verdict']}")
        md.append(f"- Гипотеза: {r['hypothesis']}")
        md.append(f"- Действие: {r['action']}")
        md.append(f"- Условие PASS: {r['pass_condition']}")
        for k, v in r["observable_result"].items():
            if k in ("rows", "details", "blocked_decisions"):
                continue
            md.append(f"- {k}: `{v}`")
        md.append(f"- Receipt: `{r['receipt']}`")
        md.append(f"- Receipt валиден (check_receipts_v2): {r['receipt_check']['valid']}"
                  + (f"; причины отклонения: {r['receipt_check']['rejected']}"
                     if r["receipt_check"]["rejected"] else ""))
        md.append("")
    if records[3]["verdict"] != "PASS":
        acc = records[3]["observable_result"]["accepted_by_both"]
        md.append("## Разбор E4 (расхождение ожидание/факт)")
        md.append("")
        md.append("Замороженный общий диалект `\\b(\\d+)/(\\d+)\\s+PASS\\b` (suite) и "
                  "`(\\d+)\\s*/\\s*(\\d+)\\s*PASS` не заякорен на границах строки, поэтому "
                  "fixtures, содержащие валидный фрагмент `N/N PASS` внутри искажённой строки, "
                  "принимаются ОБОИМИ реализациями согласованно:")
        for fx in acc:
            md.append(f"- `{fx}`")
        md.append("")
        md.append("Это подтверждает failure-mode «диалект-дрейф счётчиков / формат ABI хрупок» "
                  "из lab1_capchain.json: реестр диалектов пропускной к встроенным счётчикам. "
                  "Расхождений между suite и v12 нет (все пары согласованы), т.е. L3-кросс-чек "
                  "не нарушен — нарушен строгий критерий «все None».")
        md.append("")
    md.append("## Воспроизводимость")
    md.append("")
    md.append("```bash")
    md.append("python3 /home/z/my-project/scripts/experiments_e1_e7.py")
    md.append("```")
    md.append("")
    md.append("Каждый запуск генерирует новые nonce/файлы/времена и заново исполняет все "
              "действия; вердикты E1–E7 воспроизводятся (E4 стабильно отражает поведение "
              "замороженных диалект-реестров).")
    (REPORTS / "e_experiments_summary.md").write_text("\n".join(md), encoding="utf-8")

    print(f"EXPERIMENTS E1-E7: {passed}/7 PASS | subprocess={total_sp} | "
          f"receipts CLI-кросс-чек: {'OK' if cli_ok else 'FAIL'}")
    for r in records:
        print(f"  [{r['verdict']}] {r['exp_id']} {r['name']}")
    print(f"результаты: {REPORTS / 'e_experiments_results.json'}")
    print(f"сводка:     {REPORTS / 'e_experiments_summary.md'}")
    return 0 if passed == 7 else 1


if __name__ == "__main__":
    raise SystemExit(main())
