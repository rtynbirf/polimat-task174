#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PORTABLE-POLYMATH — TASK 20 «PORTABLE-POLYMATH».
Самодостаточное алгоритмическое ядро, переносимое через единственный
гарантированно наблюдаемый канал — текст. Отсутствие файлового носителя
больше не блокирует восстановление, аудит и воспроизведение.

Карта 16 пунктов приёмки:
 1 один .py-файл                        9 OODA-цикл (ooda_cycle)
 2 только stdlib (ast-проверка себя)   10 механическая Verify (mechanical_verify)
 3 --selftest                          11 независимый subprocess-verifier (--verify)
 4 каноническая сериализация           12 состояния OBSERVED/VERIFIED/UNKNOWN/CONTESTED/STALE
 5 SHA-256 самого источника            13 запрет выдавать исторический результат за текущий (STALE)
 6 Evidence Ledger (хеш-цепь)          14 журнал результатов (Ledger + --journal)
 7 AntiHallucination gate              15 негативные тесты (подмена файла/evidence/SHA)
 8 OBSERVE→GAP→PRIORITY→TASK→ACCEPTANCE 16 никаких заявлений о непроверенном

Только стандартная библиотека. Python 3.10+.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

MODULE_NAME = "portable_polymath"
PASS_TOTAL_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s*PASS")
VERIFY_TIMEOUT = 120


# --------------------------------------------------------------------------
# 4. Каноническая сериализация + хеши
# --------------------------------------------------------------------------

def canonical_json(obj) -> str:
    """Каноническая форма: отсортированные ключи, без пробелов, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path) -> str:
    return sha256_bytes(Path(path).read_bytes())


# --------------------------------------------------------------------------
# 5. SHA-256 самого источника (самоидентификация по байтам)
# --------------------------------------------------------------------------

def source_bytes() -> bytes:
    return Path(__file__).read_bytes()


def source_sha256() -> str:
    return sha256_bytes(source_bytes())


# --------------------------------------------------------------------------
# 12. Эпистемические состояния — первоклассные, с машиной переходов
# --------------------------------------------------------------------------

class State(str, Enum):
    OBSERVED = "OBSERVED"
    VERIFIED = "VERIFIED"
    UNKNOWN = "UNKNOWN"
    CONTESTED = "CONTESTED"
    STALE = "STALE"


ALLOWED_TRANSITIONS = {
    None: {State.OBSERVED, State.UNKNOWN},
    State.OBSERVED: {State.VERIFIED, State.CONTESTED, State.STALE},
    State.VERIFIED: {State.STALE, State.CONTESTED},
    State.CONTESTED: {State.OBSERVED, State.UNKNOWN},
    State.STALE: {State.OBSERVED, State.VERIFIED},
    State.UNKNOWN: {State.OBSERVED, State.CONTESTED},
}


class InvalidTransition(Exception):
    pass


class ClaimMachine:
    """Машина эпистемических состояний. VERIFIED→UNKNOWN запрещён: свидетельство нельзя «развидеть»."""

    def __init__(self, state: State | None = None):
        self.state = state

    def to(self, new: State) -> State:
        allowed = ALLOWED_TRANSITIONS[self.state]
        if new not in allowed:
            raise InvalidTransition(f"{self.state} → {new} запрещён; разрешено: {sorted(map(str, allowed))}")
        self.state = new
        return self.state


# --------------------------------------------------------------------------
# 6/14. Evidence Ledger — append-only журнал с хеш-цепью
# --------------------------------------------------------------------------

class GateError(Exception):
    """Антигаллюцинационный гейт: попытка записать VERIFIED без свидетельства."""


class Ledger:
    def __init__(self):
        self.entries: list[dict] = []

    def append(self, kind: str, state, claim: str, evidence: dict | None = None) -> dict:
        state_val = state.value if isinstance(state, State) else str(state)
        # 7. AntiHallucination gate: VERIFIED без свидетельства структурно невозможен
        if state_val == State.VERIFIED.value:
            if not (isinstance(evidence, dict) and evidence.get("sha256") and evidence.get("path")):
                raise GateError("VERIFIED требует evidence {path, sha256}; заявление без байтов отклонено")
        prev = self.entries[-1]["entry_hash"] if self.entries else "GENESIS"
        body = {
            "seq": len(self.entries),
            "prev": prev,
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kind": kind,
            "state": state_val,
            "claim": claim,
            "evidence": evidence or {},
        }
        body["entry_hash"] = sha256_text(canonical_json(body))
        self.entries.append(body)
        return body

    def validate(self) -> tuple[bool, str]:
        prev = "GENESIS"
        for e in self.entries:
            if e["prev"] != prev:
                return False, f"seq {e['seq']}: разрыв цепи prev"
            expected = {k: v for k, v in e.items() if k != "entry_hash"}
            if e["entry_hash"] != sha256_text(canonical_json(expected)):
                return False, f"seq {e['seq']}: entry_hash не сходится — запись изменена"
            prev = e["entry_hash"]
        return True, "цепь цела"

    def export(self) -> str:
        return canonical_json(self.entries)


# --------------------------------------------------------------------------
# 7/16. Гейт заявлений: VERIFIED только по живой проверке байтов
# --------------------------------------------------------------------------

def guarded_claim(ledger: Ledger, claim: str, target=None, evidence_sha: str | None = None) -> tuple[dict, State]:
    """Заявление проходит гейт: состояние присваивается МАШИНОЙ, а не говорящим.
    Нет артефакта → UNKNOWN. Заявленный SHA совпал с живым → VERIFIED.
    Не совпал → CONTESTED. Никакого другого пути к VERIFIED нет."""
    if target is None or evidence_sha is None:
        entry = ledger.append("CLAIM", State.UNKNOWN, claim, evidence={"target": str(target)})
        return entry, State.UNKNOWN
    actual = sha256_file(target)
    if actual == evidence_sha:
        entry = ledger.append("CLAIM", State.VERIFIED, claim,
                              evidence={"path": str(target), "sha256": actual})
        return entry, State.VERIFIED
    entry = ledger.append("CLAIM", State.CONTESTED, claim,
                          evidence={"path": str(target), "claimed_sha256": evidence_sha, "actual_sha256": actual})
    return entry, State.CONTESTED


def refresh_states(ledger: Ledger) -> dict:
    """13. Запрет выдавать исторический результат за текущий: все VERIFIED-записи
    перепроверяются по живым байтам; расхождение → REVOCATION (STALE)."""
    stale = {}
    for e in ledger.entries:
        if e["kind"] == "CLAIM" and e["state"] == State.VERIFIED.value:
            path = e["evidence"].get("path")
            if path and Path(path).is_file() and sha256_file(path) != e["evidence"].get("sha256"):
                ledger.append("REVOCATION", State.STALE,
                              f"свидетельство устарело: {e['claim']}",
                              evidence={"revokes_seq": e["seq"], "path": path,
                                        "old_sha256": e["evidence"]["sha256"],
                                        "new_sha256": sha256_file(path)})
                stale[e["seq"]] = State.STALE.value
    return stale


def report_current(ledger: Ledger) -> dict:
    """Только актуальные VERIFIED; отозванные — STALE, не VERIFIED."""
    revoked = {r["evidence"].get("revokes_seq") for r in ledger.entries if r["kind"] == "REVOCATION"}
    current, historical = [], []
    for e in ledger.entries:
        if e["kind"] != "CLAIM":
            continue
        if e["state"] == State.VERIFIED.value and e["seq"] not in revoked:
            current.append(e)
        elif e["state"] == State.VERIFIED.value or e["seq"] in revoked:
            historical.append(e)
    return {"current": current, "stale": historical}


# --------------------------------------------------------------------------
# 8/9. OBSERVE → ORIENT → DECIDE → ACT → VERIFY (OODA) с детерминированным приоритетом
# --------------------------------------------------------------------------

def observe(capabilities: list[dict]) -> list[dict]:
    """Живая проверка возможностей: НЕ кэш, НЕ память — каждый запуск пересчитывает."""
    gaps = []
    for cap in capabilities:
        ok, detail = cap["check"]()
        if not ok:
            gaps.append({"name": cap["name"], "severity": cap["severity"], "detail": detail})
    return gaps


def prioritize(gaps: list[dict]) -> list[dict]:
    """Детерминированный приоритет: severity по убыванию, затем имя по алфавиту.
    Никакой случайности, никакой памяти о прошлых запусках."""
    return sorted(gaps, key=lambda g: (-g["severity"], g["name"]))


def ooda_cycle(capabilities: list[dict], ledger: Ledger | None = None, max_iters: int = 3) -> dict:
    """OBSERVE → ORIENT → DECIDE → ACT → VERIFY → repeat, пока есть разрывы.
    Задача выбирается одна — ближайшая незакрытая по приоритету;
    критерий приёмки механический: check() == True."""
    ledger = ledger or Ledger()
    trace = []
    for _ in range(max_iters):
        gaps = observe(capabilities)
        trace.append(("OBSERVE", f"разрывов: {len(gaps)}"))
        ordered = prioritize(gaps)
        if not ordered:
            trace.append(("DECIDE", "разрывов нет — цикл завершён"))
            break
        task = ordered[0]
        cap = next((c for c in capabilities if c["name"] == task["name"]), {})
        trace.append(("DECIDE", f"задача: {task['name']} (severity {task['severity']}); "
                                f"критерий приёмки: check('{task['name']}') == True"))
        ok, detail = cap.get("fix", (lambda: (False, "fix не определён")))()
        trace.append(("ACT", f"{task['name']} → {detail}"))
        ok2, detail2 = cap.get("check", (lambda: (False, "check не определён")))()
        trace.append(("VERIFY", f"{task['name']} → {'закрыт' if ok2 else 'НЕ закрыт: ' + detail2}"))
        ledger.append("ACT", State.OBSERVED if ok2 else State.CONTESTED, f"fix {task['name']}")
    return {"trace": trace, "ledger": ledger}


# --------------------------------------------------------------------------
# 10/11. Механическая независимая проверка любого .py-артефакта
# --------------------------------------------------------------------------

def mechanical_verify(target, timeout: int = VERIFY_TIMEOUT, mutator=None) -> dict:
    """hash(target) before → subprocess(target --selftest) → capture stdout/exit
    → hash(target) after → reject if changed / exit != 0 / PASS != TOTAL / нет строки PASS
    → иначе PASS. Verifier НЕ импортирует target: только байты и subprocess."""
    target = Path(target).resolve()  # абсолютный путь: cwd=subprocess не должен ломать относительные цели
    if not target.is_file():
        return {"verdict": "FAIL", "reasons": ["target_not_found"], "target": str(target)}
    h_before = sha256_file(target)
    try:
        proc = subprocess.run([sys.executable, str(target), "--selftest"],
                              cwd=str(target.parent), capture_output=True, text=True, timeout=timeout)
        out, code = proc.stdout or "", proc.returncode
    except subprocess.TimeoutExpired:
        return {"verdict": "FAIL", "reasons": ["timeout"], "target": str(target),
                "sha256_before": h_before}
    if mutator is not None:  # только для негативных тестов: имитация подмены между шагами
        mutator()
    h_after = sha256_file(target)
    reasons = []
    if h_after != h_before:
        reasons.append("target_changed")
    if code != 0:
        reasons.append(f"exit_code={code}")
    matches = PASS_TOTAL_RE.findall(out)
    p = t = None
    if not matches:
        reasons.append("no_pass_line")
    else:
        p, t = int(matches[-1][0]), int(matches[-1][1])  # последняя = сводная строка, не внутренние счётчики
        if p != t:
            reasons.append(f"pass_mismatch={p}/{t}")
    return {
        "verdict": "PASS" if not reasons else "FAIL",
        "reasons": reasons,
        "passed": p,
        "total": t,
        "sha256_before": h_before,
        "sha256_after": h_after,
        "stdout_tail": out[-500:],
        "target": str(target),
    }


# --------------------------------------------------------------------------
# Наблюдаемые возможности ядра (каждая проверяется ЖИВО при каждом OBSERVE)
# --------------------------------------------------------------------------

def stdlib_only_check() -> tuple[bool, str]:
    try:
        tree = ast.parse(source_bytes().decode("utf-8"))
    except SyntaxError as e:
        return False, f"собственный синтаксис сломан: {e}"
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    bad = sorted(m for m in mods if m not in sys.stdlib_module_names and m != MODULE_NAME)
    return (not bad), ("импорты чисты" if not bad else f"не-stdlib импорты: {bad}")


def _tmpdir():
    return tempfile.TemporaryDirectory(prefix="polymath_")


def builtin_capabilities() -> list[dict]:
    def check_canon():
        a = canonical_json({"b": 1, "a": 2})
        return (a == '{"a":2,"b":1}', a)

    def check_selfhash():
        h = source_sha256()
        return (len(h) == 64 and all(c in "0123456789abcdef" for c in h), h[:16] + "…")

    def check_chain():
        lg = Ledger()
        lg.append("OBSERVATION", State.OBSERVED, "цепная проверка")
        ok, detail = lg.validate()
        if not ok:
            return False, detail
        e = dict(lg.entries[0])
        e["claim"] = "подделка"
        expected = {k: v for k, v in e.items() if k != "entry_hash"}
        if sha256_text(canonical_json(expected)) == e["entry_hash"]:
            return False, "тампер не обнаруживается"
        return True, "подделка записи обнаруживается"

    def check_gate():
        lg = Ledger()
        try:
            lg.append("CLAIM", State.VERIFIED, "без свидетельства")
            return False, "гейт пропустил VERIFIED без evidence"
        except GateError:
            return True, "VERIFIED без evidence отклонён"

    def check_mv_pos():
        with _tmpdir() as td:
            good = Path(td) / "good_target.py"
            good.write_text('print("SELFTEST: 2/2 PASS")\n', encoding="utf-8")
            r = mechanical_verify(good, timeout=30)
            return (r["verdict"] == "PASS" and r["passed"] == 2 and r["total"] == 2), str(r["reasons"])

    def check_mv_neg():
        with _tmpdir() as td:
            bad = Path(td) / "bad_target.py"
            bad.write_text('print("boom")\nraise SystemExit(1)\n', encoding="utf-8")
            r = mechanical_verify(bad, timeout=30)
            return (r["verdict"] == "FAIL" and any(x.startswith("exit_code") for x in r["reasons"])), str(r["reasons"])

    def check_stale():
        with _tmpdir() as td:
            f = Path(td) / "artifact.txt"
            f.write_text("v1", encoding="utf-8")
            lg = Ledger()
            _, st = guarded_claim(lg, "артефакт v1", target=f, evidence_sha=sha256_file(f))
            if st != State.VERIFIED:
                return False, f"ожидался VERIFIED, получен {st}"
            f.write_text("v2-tampered", encoding="utf-8")
            stale = refresh_states(lg)
            return (len(stale) == 1), f"stale={stale}"

    return [
        {"name": "stdlib_only_imports", "severity": 3, "check": stdlib_only_check},
        {"name": "canonical_json_deterministic", "severity": 3, "check": check_canon},
        {"name": "self_source_hash_readable", "severity": 2, "check": check_selfhash},
        {"name": "ledger_chain_tamper_evident", "severity": 3, "check": check_chain},
        {"name": "gate_refuses_unverified", "severity": 3, "check": check_gate},
        {"name": "mechanical_verify_positive", "severity": 3, "check": check_mv_pos},
        {"name": "mechanical_verify_negative", "severity": 3, "check": check_mv_neg},
        {"name": "stale_detection_live", "severity": 2, "check": check_stale},
    ]


# --------------------------------------------------------------------------
# 3. Selftest — 25 машинно проверяемых случаев, включая 15 (негативные)
# --------------------------------------------------------------------------

def run_selftest() -> int:
    cases: list[tuple[str, bool, str]] = []

    def case(name: str, ok: bool, detail: str = ""):
        cases.append((name, bool(ok), detail))

    # --- каноническая сериализация (п.4)
    case("T01 canonical: sort+no-space форма", canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}')
    case("T02 canonical: порядок вставки не влияет",
         canonical_json({"x": [1, 2], "a": {"zz": 1, "aa": 2}}) ==
         canonical_json({"a": {"aa": 2, "zz": 1}, "x": [1, 2]}))

    # --- хеши и самохеш (п.5)
    case("T03 sha256_text: вектор 'abc'",
         sha256_text("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    _h = source_sha256()
    case("T04 source_sha256: 64 hex", len(_h) == 64 and all(c in "0123456789abcdef" for c in _h), _h[:16] + "…")
    case("T05 source_sha256: стабилен внутри запуска", source_sha256() == _h)

    # --- машина состояний (п.12)
    try:
        m = ClaimMachine()
        m.to(State.OBSERVED); m.to(State.VERIFIED); m.to(State.STALE); m.to(State.OBSERVED); m.to(State.VERIFIED)
        case("T06 машина состояний: OBSERVED→VERIFIED→STALE→OBSERVED→VERIFIED", m.state == State.VERIFIED)
    except InvalidTransition as e:
        case("T06 машина состояний", False, str(e))
    try:
        m2 = ClaimMachine(State.VERIFIED); m2.to(State.UNKNOWN)
        case("T07 машина состояний: VERIFIED→UNKNOWN запрещён", False, "переход прошёл")
    except InvalidTransition:
        case("T07 машина состояний: VERIFIED→UNKNOWN запрещён", True)
    try:
        m3 = ClaimMachine(); m3.to(State.VERIFIED)
        case("T08 машина состояний: None→VERIFIED напрямую запрещён", False, "переход прошёл")
    except InvalidTransition:
        case("T08 машина состояний: None→VERIFIED напрямую запрещён", True)

    # --- гейт и guarded_claim (п.7/16)
    lg = Ledger()
    try:
        lg.append("CLAIM", State.VERIFIED, "заявление без байтов")
        case("T09 гейт: VERIFIED без evidence → GateError", False, "гейт пропустил")
    except GateError:
        case("T09 гейт: VERIFIED без evidence → GateError", True)
    e1, s1 = guarded_claim(lg, "без артефакта")
    case("T10 guarded_claim: нет артефакта → UNKNOWN", s1 == State.UNKNOWN and e1["state"] == "UNKNOWN")

    with _tmpdir() as td:
        f = Path(td) / "artifact.bin"
        f.write_bytes(b"REAL-BYTES")
        real = sha256_file(f)
        e2, s2 = guarded_claim(lg, "артефакт настоящий", target=f, evidence_sha=real)
        case("T11 guarded_claim: живой SHA совпал → VERIFIED",
             s2 == State.VERIFIED and e2["evidence"]["sha256"] == real)
        e3, s3 = guarded_claim(lg, "ложный SHA", target=f, evidence_sha="f" * 64)
        case("T12 guarded_claim: подменённый SHA → CONTESTED", s3 == State.CONTESTED,
             str(e3["evidence"].get("actual_sha256", "")[:12] + "…"))

        # --- свежесть и запрет исторического (п.13)
        stale = refresh_states(lg)
        case("T13 refresh: байты не менялись → отзывов нет", len(stale) == 0)
        f.write_bytes(b"SUBSTITUTED-BYTES")
        stale = refresh_states(lg)
        case("T14 refresh: подмена evidence → STALE", len(stale) == 1 and
             all(v == "STALE" for v in stale.values()), str(stale))
        rep = report_current(lg)
        case("T15 report_current: отозванное не выдаётся за текущее",
             all(e["seq"] not in stale for e in rep["current"]) and len(rep["stale"]) >= 1)

    # --- целость журнала (п.6/14/15)
    ok, detail = lg.validate()
    case("T16 журнал: цепь цела после всех операций", ok, detail)
    lg2 = Ledger()
    lg2.append("OBSERVATION", State.OBSERVED, "запись А")
    lg2.append("OBSERVATION", State.OBSERVED, "запись Б")
    lg2.entries[0]["claim"] = "ПОДДЕЛКА"
    ok, detail = lg2.validate()
    case("T17 журнал: подмена записи обнаружена", not ok, detail)
    e_b = lg.entries[-1]
    case("T18 журнал: prev сшивает записи", e_b["prev"] == lg.entries[-2]["entry_hash"])
    roundtrip = json.loads(lg.export())
    case("T19 журнал: канонический экспорт обратим", roundtrip == lg.entries)

    # --- mechanical_verify: позитив и негативы (п.10/11/15)
    with _tmpdir() as td:
        good = Path(td) / "good.py"
        good.write_text('print("SELFTEST: 2/2 PASS")\n', encoding="utf-8")
        r = mechanical_verify(good, timeout=30)
        case("T20 verify: честная цель → PASS, 2/2",
             r["verdict"] == "PASS" and r["passed"] == 2 and r["total"] == 2)

        bad = Path(td) / "bad.py"
        bad.write_text('print("SELFTEST: 1/3 PASS")\n', encoding="utf-8")
        r = mechanical_verify(bad, timeout=30)
        case("T21 verify: PASS != TOTAL → FAIL(pass_mismatch)",
             r["verdict"] == "FAIL" and any(x.startswith("pass_mismatch") for x in r["reasons"]), str(r["reasons"]))

        silent = Path(td) / "silent.py"
        silent.write_text('print("работаю, но счётчика нет")\n', encoding="utf-8")
        r = mechanical_verify(silent, timeout=30)
        case("T22 verify: нет строки PASS → FAIL(no_pass_line)",
             r["verdict"] == "FAIL" and "no_pass_line" in r["reasons"])

        crash = Path(td) / "crash.py"
        crash.write_text('raise SystemExit(1)\n', encoding="utf-8")
        r = mechanical_verify(crash, timeout=30)
        case("T23 verify: exit != 0 → FAIL(exit_code)",
             r["verdict"] == "FAIL" and any(x.startswith("exit_code") for x in r["reasons"]))

        swap = Path(td) / "swap.py"
        swap.write_text('print("SELFTEST: 3/3 PASS")\n', encoding="utf-8")

        def _tamper():
            swap.write_bytes(swap.read_bytes() + b"# TAMPERED\n")

        r = mechanical_verify(swap, timeout=30, mutator=_tamper)
        case("T24 verify: цель изменена между хешами → FAIL(target_changed)",
             r["verdict"] == "FAIL" and "target_changed" in r["reasons"], str(r["reasons"]))

    # --- OODA: живой цикл (п.8/9)
    lg3 = Ledger()
    healthy = builtin_capabilities()
    res = ooda_cycle(healthy, lg3, max_iters=2)
    case("T25 OODA: здоровое ядро — разрывов нет",
         any("разрывов нет" in d for _, d in res["trace"] if _ == "DECIDE"),
         res["trace"][-1][1])

    flags = {"a": True, "z": True, "f": True}

    def mk_check(key):
        def check():
            return (not flags[key], "сломан" if flags[key] else "исправлен")
        return check

    def mk_fix(key):
        def fix():
            flags[key] = False
            return True, f"{key}: починено"
        return fix

    caps = [{"name": "a_priority_high", "severity": 3, "check": mk_check("a"), "fix": mk_fix("a")},
            {"name": "z_priority_low", "severity": 2, "check": mk_check("z"), "fix": mk_fix("z")},
            {"name": "fixable", "severity": 3, "check": mk_check("f"), "fix": mk_fix("f")}]
    res2 = ooda_cycle(caps, max_iters=5)
    acts = [d for s, d in res2["trace"] if s == "DECIDE" and s != "OBSERVE"]
    first_fix = acts[0] if acts else ""
    case("T26 приоритет: первым выбран a_priority_high (sev 3, алфавит)", "a_priority_high" in first_fix, first_fix)
    gap_left = observe(caps)
    case("T27 OODA: все разрывы закрыты после цикла", len(gap_left) == 0, str([g["name"] for g in gap_left]))

    # --- сводка
    passed = sum(1 for _, ok, _ in cases if ok)
    print(f"источник: sha256={source_sha256()}")
    for name, ok, detail in cases:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    print(f"SELFTEST: {passed}/{len(cases)} PASS")
    return 0 if passed == len(cases) else 1


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def cmd_verify(target) -> int:
    r = mechanical_verify(target)
    print(f"цель: {r.get('target')}")
    print(f"sha256 до : {r.get('sha256_before')}")
    print(f"sha256 после: {r.get('sha256_after')}")
    if r.get("passed") is not None:
        print(f"счётчик: {r['passed']}/{r['total']}")
    for reason in r.get("reasons", []):
        print(f"основание отказа: {reason}")
    print(f"INDEPENDENT VERIFY: {r['verdict']}")
    return 0 if r["verdict"] == "PASS" else 1


def cmd_observe() -> int:
    lg = Ledger()
    caps = builtin_capabilities()
    for cap in caps:
        ok, detail = cap["check"]()
        state = State.OBSERVED if ok else State.CONTESTED
        lg.append("OBSERVATION", state, f"{cap['name']}: {detail}")
        print(f"  [{'ЖИВО' if ok else 'РАЗРЫВ'}] {cap['name']} — {detail}")
    gaps = observe(caps)
    print(f"ИТОГ OBSERVE: разрывов {len(gaps)}; источник sha256={source_sha256()}")
    return 0 if not gaps else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PORTABLE-POLYMATH (TASK 20): самодостаточное переносимое ядро")
    ap.add_argument("--selftest", action="store_true", help="25 машинных проверок ядра")
    ap.add_argument("--verify", metavar="TARGET", help="независимая механическая проверка .py-артефакта")
    ap.add_argument("--observe", action="store_true", help="живая проверка всех возможностей ядра")
    ap.add_argument("--journal", action="store_true", help="канонический экспорт Evidence Ledger")
    args = ap.parse_args(argv)

    if args.selftest:
        return run_selftest()
    if args.verify:
        return cmd_verify(args.verify)
    if args.observe:
        return cmd_observe()
    if args.journal:
        print(Ledger().export() or "[]")
        print("журнал живёт внутри одного запуска; персистентность — через текстовый канал")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
