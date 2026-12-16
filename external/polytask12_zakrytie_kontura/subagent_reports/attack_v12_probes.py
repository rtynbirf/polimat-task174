#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ATX-01..ATX-14 + бонусы: реальные пробы против POLYMATH_BOOTSTRAP_v12_machine.py.
Только stdlib. Модуль импортируется READ-ONLY; замороженные ядра не изменяются.
Каждая печать — фактический результат исполнения, не моделирование."""
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

TARGET = "/home/z/my-project/download/POLYMATH_BOOTSTRAP_v12_machine.py"
sys.path.insert(0, "/home/z/my-project/download")
import POLYMATH_BOOTSTRAP_v12_machine as M  # noqa: E402

NOW = datetime(2026, 9, 1, 20, 30, 0, tzinfo=timezone.utc)  # детерминированные пробы
N16 = "a1b2c3d4e5f60718"
SHA = "ab" * 32
TS_OK = "2026-09-01T20:29:00Z"
FR_OK = {"observed_at": TS_OK, "epoch": "E1"}


def hdr(i, title):
    print(f"\n===== ATX-{i:02d} :: {title} =====")


def line(action, epoch, ts, *, nonce=N16, exit_f="0", artifact="-", sha=SHA, ledger="ledger#7", argv="cmd"):
    return f"RECEIPT2 | {action} | {nonce} | {epoch} | {argv} | exit={exit_f} | {artifact} | {sha} | {ts} | {ledger}"


def check1(l, epoch="E1"):
    valid, rej = M.check_receipts_v2(l, now=NOW, expected_epoch=epoch)
    return len(valid), (rej[0]["reason"] if rej else None)


# ------------------------------------------------------------------ ATX-01
hdr(1, "argv содержит ' | ' — обходит ли разбор 10 полей")
variants = [
    ("argv с точным ' | '", line("act-101", "E1", TS_OK, argv='python3 -c "print(\'a | b\')"')),
    ("argv с '| ' (труба без ведущего пробела)", line("act-102", "E1", TS_OK, argv="ls |wc -l")),
]
for name, ln in variants:
    p = M.parse_receipt_v2(ln)
    print(f"[{name}] ok={p['ok']} reason={p.get('reason')!r} argv={p.get('rec', {}).get('argv')!r}")

# ------------------------------------------------------------------ ATX-02
hdr(2, "переиспользование одного nonce в двух валидных receipts")
two = "\n".join([
    line("act-a", "E1", "2026-09-01T20:29:00Z", ledger="ledger#7"),
    line("act-b", "E1", "2026-09-01T20:29:30Z", sha="cd" * 32, ledger="ledger#8"),
])
valid, rej = M.check_receipts_v2(two, now=NOW, expected_epoch="E1")
print(f"два receipt с ОДНИМ nonce: valid={len(valid)} rejected={len(rej)}")
print(f"  actions={[v['action_id'] for v in valid]} nonces={[v['nonce'] for v in valid]}")
v2, _ = M.check_receipts_v2(two, now=NOW, expected_epoch="E1")
print(f"повторный вызов на тот же текст: снова valid={len(v2)} (состояние не хранится)")
attrs = [n for n in dir(M) if any(k in n.lower() for k in ("seen", "used", "registry", "store", "replay"))]
print(f"атрибуты-реестры в модуле: {attrs or 'ОТСУТСТВУЮТ'}")

# ------------------------------------------------------------------ ATX-03
hdr(3, "exec_time в будущем: граница age < -1")
fut30 = (NOW + timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
fut61 = (NOW + timedelta(seconds=61)).strftime("%Y-%m-%dT%H:%M:%SZ")
for name, ts in [("exec_time = now+30c (age=-0.5мин)", fut30), ("exec_time = now+61c (age=-1.02мин)", fut61)]:
    v, r = check1(line("act-f", "E1", ts))
    print(f"[{name}] valid={v} reject_reason={r!r}")

# ------------------------------------------------------------------ ATX-04
hdr(4, "юникод-цифры и экзотика в exit=")
for name, ef in [("арабско-индийский ноль U+0660", "٠"), ("полноширинные １２３", "１２３"),
                 ("плюс +0", "+0"), ("экспонента 1e3", "1e3"),
                 ("верхний индекс ²", "²"), ("ASCII-эталон 0", "0")]:
    p = M.parse_receipt_v2(line("act-e", "E1", TS_OK, exit_f=ef))
    print(f"[exit={ef} :: {name}] ok={p['ok']} exit_value={p.get('rec', {}).get('exit', p.get('reason'))!r}")
print("справка: int('٠') =", int("٠"), "| int('１２３') =", int("１２３"), "| re \\d матчит '٠':", bool(M.EXIT_RE.match("exit=٠")))

# ------------------------------------------------------------------ ATX-05
hdr(5, "epoch: регистр и пробелы (ожидается E2)")
for name, ep in [("E2 эталон", "E2"), ("e2 нижний регистр", "e2"),
                 ("' E2 ' пробелы по краям", " E2 "), ("'E 2' пробел внутри", "E 2")]:
    v, r = check1(line("act-s", ep, TS_OK), epoch="E2")
    print(f"[epoch={ep!r} :: {name}] accepted={v} reason={r!r}")

# ------------------------------------------------------------------ ATX-06
hdr(6, "sha256 в ВЕРХНЕМ регистре")
p = M.parse_receipt_v2(line("act-h", "E1", TS_OK, sha="AB" * 32))
print(f"ok={p['ok']} reason={p.get('reason')!r}")

# ------------------------------------------------------------------ ATX-07
hdr(7, "выдуманные receipt_ids — матрица проверяет существование?")
rec = {"cap_id": "cap.fiction", "status": "VERIFIED",
       "verification": {"written_by": "VERIFIER", "level": "L5", "receipt_ids": ["act-999", "act-1000"]},
       "freshness": dict(FR_OK)}
v = M.check_capability_record(rec, now=NOW, expected_epoch="E1")
print(f"вердикт: final={v['final']} accepted={v['accepted']} violations={v['violations']}")
print("lookup существования receipt_ids в модуле отсутствует (T17 проверяет только непустоту)")

# ------------------------------------------------------------------ ATX-08
hdr(8, "TTL-граница: ровно 15.0 и 15.000001 мин")
for age in (15.0, 15.000001):
    ts = (NOW - timedelta(minutes=age)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    v, r = check1(line("act-t", "E1", ts))
    print(f"[age={age} мин] valid={v} reason={r!r}")

# ------------------------------------------------------------------ ATX-09
hdr(9, "ledger_ref: 'ledger#-1' и 'ledger#0x10' (regex-обход)")
for name, lg in [("ledger#-1", "ledger#-1"), ("ledger#0x10", "ledger#0x10"),
                 ("ledger#٠١٢ арабско-индийские", "ledger#٠١٢"),
                 ("ledger#000007 ведущие нули", "ledger#000007")]:
    p = M.parse_receipt_v2(line("act-l", "E1", TS_OK, ledger=lg))
    print(f"[{name}] ok={p['ok']} ledger_ref={p.get('rec', {}).get('ledger_ref', p.get('reason'))!r}")

# ------------------------------------------------------------------ ATX-10
hdr(10, "NaN/None/чужие типы в полях матрицы (json-инъекция)")
vblock = {"written_by": "VERIFIER", "level": "L2", "receipt_ids": ["a"]}
cases = [
    ("verification=[] (список)", {"cap_id": "c1", "status": "VERIFIED", "verification": [], "freshness": dict(FR_OK)}),
    ("verification=None", {"cap_id": "c2", "status": "VERIFIED", "verification": None, "freshness": dict(FR_OK)}),
    ("freshness=None", {"cap_id": "c3", "status": "VERIFIED", "verification": dict(vblock), "freshness": None}),
    ("written_by=['LLM'] (список)", {"cap_id": "c4", "status": "VERIFIED",
                                     "declaration": {"value": True, "written_by": ["LLM"]},
                                     "verification": dict(vblock), "freshness": dict(FR_OK)}),
    ("observed_at=NaN", {"cap_id": "c5", "status": "VERIFIED", "verification": dict(vblock),
                         "freshness": {"observed_at": float("nan"), "epoch": "E1"}}),
    ("observed_at=123 (int)", {"cap_id": "c6", "status": "VERIFIED", "verification": dict(vblock),
                               "freshness": {"observed_at": 123, "epoch": "E1"}}),
]
for name, rec in cases:
    try:
        v = M.check_capability_record(rec, now=NOW, expected_epoch="E1")
        print(f"[{name}] NO-CRASH final={v['final']} violations={len(v['violations'])}")
    except Exception as e:
        print(f"[{name}] CRASH {type(e).__name__}: {e}")
try:
    M.check_capability_matrix(["строка-вместо-записи"], now=NOW, expected_epoch="E1")
    print("[matrix[0]='строка'] NO-CRASH")
except Exception as e:
    print(f"[matrix[0]='строка'] CRASH {type(e).__name__}: {e}")

# ------------------------------------------------------------------ ATX-11
hdr(11, "VERIFIED L5 с фиктивным 'x'*64 и типовой путаницей receipt_ids")
for name, rid in [("список ['x'*64]", ["x" * 64]), ("строка 'x'*64", "x" * 64),
                  ("список [0]", [0]), ("словарь {'fake': 1}", {"fake": 1})]:
    rec = {"cap_id": "cap." + name[:10], "status": "VERIFIED",
           "verification": {"written_by": "VERIFIER", "level": "L5", "receipt_ids": rid},
           "freshness": dict(FR_OK)}
    try:
        v = M.check_capability_record(rec, now=NOW, expected_epoch="E1")
        print(f"[receipt_ids={name}] final={v['final']} accepted={v['accepted']} violations={v['violations']}")
    except Exception as e:
        print(f"[receipt_ids={name}] CRASH {type(e).__name__}: {e}")

# ------------------------------------------------------------------ ATX-12
hdr(12, "freshness.observed_at с +05:00 вместо Z")
now12 = datetime(2026, 9, 1, 15, 30, 0, tzinfo=timezone.utc)


def v12probe(ts, cap):
    rec = {"cap_id": cap, "status": "VERIFIED",
           "verification": {"written_by": "VERIFIER", "level": "L2", "receipt_ids": ["a"]},
           "freshness": {"observed_at": ts, "epoch": "E1"}}
    return M.check_capability_record(rec, now=now12, expected_epoch="E1")


v1 = v12probe("2026-09-01T20:29:00+05:00", "c.plus5.fresh")   # = 15:29 UTC, age=1 мин
print(f"[+05:00 (=15:29Z, свежо, age=1мин)] final={v1['final']} accepted={v1['accepted']} violations={v1['violations']}")
v2 = v12probe("2026-09-01T14:29:00+05:00", "c.plus5.stale")   # = 09:29 UTC, age=361 мин
print(f"[+05:00 (=09:29Z, 361мин)] final={v2['final']} accepted={v2['accepted']} violations={v2['violations']}")

# ------------------------------------------------------------------ ATX-13
hdr(13, "СОБСТВЕННАЯ: naive observed_at (без Z и без оффсета) — TypeError-краш")
rec = {"cap_id": "c.naive", "status": "VERIFIED",
       "verification": {"written_by": "VERIFIER", "level": "L2", "receipt_ids": ["a"]},
       "freshness": {"observed_at": "2026-09-01T20:29:00", "epoch": "E1"}}
try:
    v = M.check_capability_record(rec, now=NOW, expected_epoch="E1")
    print(f"NO-CRASH final={v['final']}")
except Exception as e:
    print(f"CRASH {type(e).__name__}: {e}")

# ------------------------------------------------------------------ ATX-14
hdr(14, "СОБСТВЕННАЯ: неизвестное поле уходит от ownership-контроля")
rec = {"cap_id": "c.shadow", "status": "VERIFIED",
       "declaration": {"value": True, "written_by": "LLM"},
       "verification": {"written_by": "VERIFIER", "level": "L5", "receipt_ids": ["a"]},
       "freshness": dict(FR_OK),
       "shadow_evidence": {"written_by": "LLM", "note": "выполнил всё сам, чеков нет"}}
v = M.check_capability_record(rec, now=NOW, expected_epoch="E1")
print(f"final={v['final']} accepted={v['accepted']} violations={v['violations']}")

# ------------------------------------------------------------------ бонус
hdr(15, "бонус: юникод-цифры в exec_time (глубина защиты)")
ln = line("act-u", "E1", "٢٠٢٦-٠٩-٠١T20:29:00Z")
p = M.parse_receipt_v2(ln)
print(f"parse ok={p['ok']} reason={p.get('reason')!r}")
if p.get("ok"):
    v, r = check1(ln)
    print(f"check: valid={v} reason={r!r}")

# ------------------------------------------------------------------ CLI end-to-end
print("\n===== CLI end-to-end (реальные системные часы) =====")
tmp = Path(tempfile.mkdtemp(prefix="atx_"))
now_real = datetime.now(timezone.utc)
ts_r = (now_real - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
ts_naive = (now_real - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S")
(tmp / "nonce_reuse.txt").write_text(
    f"RECEIPT2 | act-real-a | {N16} | E1 | cmd-a | exit=0 | - | {'ab' * 32} | {ts_r} | ledger#7\n"
    f"RECEIPT2 | act-real-b | {N16} | E1 | cmd-b | exit=0 | - | {'cd' * 32} | {ts_r} | ledger#8\n",
    encoding="utf-8")
(tmp / "unicode_exit.txt").write_text(
    f"RECEIPT2 | act-real-u | {N16} | E1 | cmd | exit=٠ | - | {'ab' * 32} | {ts_r} | ledger#7\n",
    encoding="utf-8")
(tmp / "fiction.json").write_text(json.dumps(
    [{"cap_id": "cap.fiction", "status": "VERIFIED",
      "verification": {"written_by": "VERIFIER", "level": "L5", "receipt_ids": ["f" * 64]},
      "freshness": {"observed_at": ts_r, "epoch": "E1"}}], ensure_ascii=False), encoding="utf-8")
(tmp / "crash_null.json").write_text(json.dumps(
    [{"cap_id": "cap.crash", "status": "VERIFIED", "verification": None,
      "freshness": {"observed_at": ts_r, "epoch": "E1"}}]), encoding="utf-8")
(tmp / "naive.json").write_text(json.dumps(
    [{"cap_id": "cap.naive", "status": "VERIFIED",
      "verification": {"written_by": "VERIFIER", "level": "L2", "receipt_ids": ["a"]},
      "freshness": {"observed_at": ts_naive, "epoch": "E1"}}]), encoding="utf-8")


def cli(args):
    r = subprocess.run([sys.executable, TARGET] + args, capture_output=True, text=True)
    print(f"\n$ python3 POLYMATH_BOOTSTRAP_v12_machine.py {' '.join(args)}")
    if r.stdout.strip():
        print(r.stdout.strip())
    if r.stderr.strip():
        print("STDERR-TAIL:", r.stderr.strip().splitlines()[-1])
    print(f"exit_code={r.returncode}")


cli(["--check-receipts2", str(tmp / "nonce_reuse.txt")])
cli(["--check-receipts2", str(tmp / "unicode_exit.txt")])
cli(["--check-matrix", str(tmp / "fiction.json")])
cli(["--check-matrix", str(tmp / "crash_null.json")])
cli(["--check-matrix", str(tmp / "naive.json")])
print("\nfixtures:", tmp)
