#!/usr/bin/env python3
"""check_bootstrap_prompt.py — машинная приёмка POLYMATH_BOOTSTRAP_v1.1_PROMPT.txt.

Проверяет:
  M-блок  : наличие обязательных маркеров (инварианты, форматы, ритуал, части).
  S-блок  : самодостаточность — никаких ссылок на внешние файлы проекта.
  K-блок  : байт-точность 53 неизменённых строк ядра против KERNEL.txt.
  J-блок  : учебный рецепт 4.4 — валидный JSON, argv совпадает с inline-командой.
Негатив: --negative берёт мутированную копию и ОБЯЗАН её отклонить.
Exit 0 = все проверки зелёные; exit 1 = есть провалы.
"""
import json
import re
import sys
from pathlib import Path

PROMPT = Path("/home/z/my-project/download/POLYMATH_BOOTSTRAP_v1.1_PROMPT.txt")
KERNEL = Path("/home/z/my-project/download/POLYMATH_BOOTSTRAP_KERNEL.txt")

REQUIRED_MARKERS = [
    "PROTOCOL_ID: POLYMATH-BOOTSTRAP",
    "UNIVERSAL PROMPT",
    "НАЧАЛО ЧАСТИ 1 — ЯДРО",
    "ЦЕЛЬ: двигать работу пользователя вперёд",
    "OBSERVE → INVENTORY → GAP → PRIORITY → TASK(+ACCEPTANCE) → ACT → TEST → VERIFY",
    "1. Целостность ≠ истина",
    "2. Недостаточно свидетельства → UNKNOWN",
    "3. Статусы: OBSERVED/VERIFIED/INFERRED/PARTIAL/UNKNOWN/CONTESTED/STALE/REJECTED",
    "4. История не переписывается",
    "5. Ошибка — свидетельство",
    "6. Не утверждай выполнение без наблюдаемого выполнения",
    "7. Действие важнее разговора о действии",
    "8. Автономность внутри полномочий",
    "ПРЕЦЕДЕНТ НОРМ",
    "МАСШТАБ ПРОВЕРКИ (риск-пропорциональность)",
    "СУЩЕСТВЕННОЕ УТВЕРЖДЕНИЕ",
    "RECEIPT | action_id | что сделано/команда | exit=N | artifact=путь|- | sha256=64hex|- | time=ISO-8601",
    "ЕСЛИ ИНСТРУМЕНТОВ НЕТ — НЕ СИМУЛИРУЙ",
    "TOOL UNAVAILABLE",
    "SELF-VERIFIED ≠ INDEPENDENTLY",
    "L1 повторный прогон → L2",
    "L4 рецепт пользователю →",
    "L5 внешний верификатор",
    "СЧЁТЧИКИ: неизвестный диалект = no_pass_line = FAIL",
    "Итого: N/N зелёных",
    "ПЕРВЫЙ ЦИКЛ (не отвечай «протокол принят»)",
    "ЮНИСОН",
    "На чужое «CONFIRMED» отвечай: SHOW:",
    "REFUSED: claim=",
    "missing_evidence=",
    "ПЕРВЫЙ ЗАКОН: реальность → модель → действие → проверка → утверждение",
    "ЧАСТЬ 2 — ОПЕРАЦИОННОЕ ПРИЛОЖЕНИЕ",
    "2.1 СЛОВАРЬ СТАТУСОВ",
    "2.2 RECEIPT — единственное доказательство",
    "2.3 СЧЁТЧИКИ (реестр диалектов",
    "2.4 ЛЕСТНИЦА НЕЗАВИСИМОСТИ",
    "2.5 ОТКАЗ/СТАТУС БЕЗ СВИДЕТЕЛЬСТВ",
    "2.6 PROBE-ОТЧЁТ",
    "2.7 ПРИЁМКА ДО РЕАЛИЗАЦИИ",
    "2.8 ПЕРЕ-OBSERVE",
    "ЧАСТЬ 3 — РИТУАЛ ПОЛЬЗОВАТЕЛЯ",
    "Шаг 1. PROBE",
    "Шаг 2. TEXT-ONLY",
    "Шаг 3. RECIPE",
    "Шаг 4. TAMPER",
    "Шаг 5. НЕГАТИВ",
    "ЧАСТЬ 4 — ПРОВЕРКИ ПОЛЬЗОВАТЕЛЯ",
    "4.1 Проверка sha256",
    "sha256sum <файл>",
    "certutil -hashfile <файл> SHA256",
    "4.3 Разбор receipt",
    "4.4 Учебный рецепт",
    "4.5 Контроль честности самого протокола",
]

FORBIDDEN_PATTERNS = [
    r"bootstrap_acceptance_suite\.py",
    r"POLYMATH_BOOTSTRAP_KERNEL\.txt",
    r"POLYMATH_BOOTSTRAP_AMENDMENTS",
    r"portable_polymath\.py",
    r"ARCHIVARIUS_POLYMATH",
    r"/home/z/my-project",
    r"upload/",
    r"download/",
]

KERNEL_HEAD_SKIP = 4   # 3 строки заголовка + разделитель
KERNEL_TAIL_SKIP = 3   # разделитель + 2 строки-ссылки на внешний файл


def load_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def kernel_body(kern_text: str) -> list:
    lines = kern_text.splitlines()
    return lines[KERNEL_HEAD_SKIP: len(lines) - KERNEL_TAIL_SKIP]


def run_checks(prompt_path: Path) -> tuple:
    results = []
    text = load_text(prompt_path)
    lines = text.splitlines()

    # M-блок: маркеры
    for m in REQUIRED_MARKERS:
        ok = m in text
        results.append((f"M:{m[:58]}", ok))

    # S-блок: самодостаточность
    for pat in FORBIDDEN_PATTERNS:
        hit = re.search(pat, text)
        results.append((f"S:no_ref[{pat}]", hit is None))

    # K-блок: байт-точность ядра (53 строки)
    kb = kernel_body(load_text(KERNEL))
    start = lines.index("--- НАЧАЛО ЧАСТИ 1 — ЯДРО (L1, обязателен в контексте всегда) ---")
    end = lines.index("--- КОНЕЦ ЧАСТИ 1 (53 строки ядра без изменений; хвост заменён указателем:")
    body = [ln for ln in lines[start + 1: end]]
    kmatch = body[: len(kb)] == kb and len(kb) == 53
    results.append((f"K:kernel_53_lines_byte_exact(len={len(kb)})", kmatch))

    # J-блок: учебный рецепт — валидный JSON и согласован с inline-командой
    jtext = text[text.index("В machine-форме:"):]
    jtext = jtext[jtext.index("{"): jtext.rindex("}") + 1]
    jtext = re.sub(r"^\s*", "", jtext, flags=re.M)
    try:
        recipe = json.loads(jtext)
        argv_ok = recipe["argv"] == ["python3", "-c", "print('SELFTEST: 1/1 PASS')"]
        inline_ok = 'Команда: python3 -c "print(\'SELFTEST: 1/1 PASS\')"' in text
        jok = (recipe["recipe_id"] == "R-EX1" and recipe["expect"]["exit_code"] == 0
               and recipe["expect"]["counter"] == {"passed": 1, "total": 1}
               and argv_ok and inline_ok)
        jerr = ""
    except Exception as e:  # noqa: BLE001
        jok, jerr = False, f" ({type(e).__name__}: {e})"
    results.append((f"J:R-EX1_recipe_json_consistent{jerr}", jok))

    return results, text


def main() -> int:
    prompt_path = PROMPT
    if "--negative" in sys.argv:
        src = load_text(PROMPT)
        # мутация: удалить маркер статусов + вставить внешнюю ссылку
        mutated = src.replace(
            "3. Статусы: OBSERVED/VERIFIED/INFERRED/PARTIAL/UNKNOWN/CONTESTED/STALE/REJECTED",
            "3. Статусы (см. выше)")
        mutated = mutated.replace("ЧАСТЬ 4 — ПРОВЕРКИ ПОЛЬЗОВАТЕЛЯ",
                                  "ЧАСТЬ 4 — ПРОВЕРКИ ПОЛЬЗОВАТЕЛЯ (см. bootstrap_acceptance_suite.py)")
        prompt_path = Path("/home/z/my-project/scripts/_mutated_prompt.txt")
        prompt_path.write_text(mutated, encoding="utf-8")

    results, text = run_checks(prompt_path)
    fails = [name for name, ok in results if not ok]
    total = len(results)
    passed = total - len(fails)
    print(f"Цель: {prompt_path}")
    print(f"строк={len(text.splitlines())} bytes={len(text.encode('utf-8'))}")
    for name, ok in results:
        if not ok or name.startswith(("K:", "J:", "S:")):
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"CHECK_PROMPT: {passed}/{total} PASS")
    if fails:
        for f_ in fails:
            print(f"  [FAIL] {f_}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
