#!/usr/bin/env python3
"""
CNC302 Лаб 8 — GenAI аналитик: байгалийн хэлээр цаг цувааны өгөгдөл асуух

Урсгал:
  асуулт (монгол/англи)
      ↓ Ollama (ЗӨӨВРИЙН КОМПЬЮТЕР дээрх локал LLM, :11434)
  SQL асуулга
      ↓ ХАМГААЛАЛТЫН ШҮҮЛТ  ← энэ хэсэг хамгийн чухал
  InfluxDB 3 (ЗӨӨВРИЙН КОМПЬЮТЕР, :8181)
      ↓ мөрүүд
      ↓ Ollama (хариу боловсруулах)
  байгалийн хэлээр хариулт

⚠ ЯАГААД LLM НЬ PI ДЭЭР БИШ ВЭ:
  Raspberry Pi 3B-д НИЙТ 1 GB санах ой (`MemTotal` ~925 MiB) байна.
  Энэ лабораторийн qwen2.5:1.5b (Q4_K_M) загварын файл ганцаараа 986 MB
  (~940 MiB, ollama.com/library/qwen2.5), дээрээс нь KV кэш (Ollama-гийн
  анхдагч контекст 4096 токен) ба ажиллах орчин нэмэгдэнэ. Өөрөөр хэлбэл
  1.5B загвар Pi 3B-д БАГТАХГҮЙ; 0.5B (398 MB) багтаж магадгүй ч ирмэгийн
  үүрэгт зай үлдээхгүй, SQL-ийн чанар хэт сул. GPU/NPU хурдасгуур ч
  байхгүй, зөвхөн 4×Cortex-A53. Тиймээс LLM нь ҮҮЛНИЙ давхаргад (зөөврийн компьютер)
  амьдарч, Pi нь ИРМЭГИЙН үүргээ хадгална: мэдрэгч, шүүлт, жижиг
  TFLite дүгнэлт, store-and-forward. Энэ бол архитектурын шийдвэр —
  "юуг хаана тооцоолох вэ" гэсэн лабораторийн гол асуултын хариу.

⚠ ГОЛ СУРГАМЖ: LLM бол ИТГЭМЖЛЭГДЭХГҮЙ оролт үүсгэгч. Түүний гаргасан
SQL-ийг шууд ажиллуулах нь хэрэглэгчийн оруулсан SQL-ийг шууд ажиллуулахтай
адил. Тиймээс `guard_sql()` функц заавал шаардлагатай.

  # Зөөврийн компьютер дээр (энгийн тохиолдол)
  python3 ask.py "сүүлийн 6 цагт хамгийн их чичиргээтэй 5 төхөөрөмж аль нь вэ"
  python3 ask.py --show-sql "dev0001-ийн өнөөдрийн дундаж температур"
  python3 ask.py --dry-run "ямар нэг зүйл"        # LLM-гүй, шүүлтийг турших

  # Pi 3B дээрээс асуух бол зөөврийн компьютерийн IP-г заана
  python3 ask.py --ollama http://192.168.1.100:11434 \\
      --influx http://192.168.1.100:8181 "сүүлийн цагийн дундаж хэм"
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

import httpx

SCHEMA_DOC = """
Хүснэгт: telemetry
  time            TIMESTAMP   — хэмжилтийн агшин
  site            VARCHAR     — байршил (ж: shutis)
  area            VARCHAR     — талбай (ж: mhts)
  line            VARCHAR     — шугам (ж: lab)
  device          VARCHAR     — төхөөрөмжийн ID (ж: pi3b-01, dev0001)
  temperature     DOUBLE      — хэм, °C
  humidity        DOUBLE      — чийг, %
  vibration_rms   DOUBLE      — чичиргээний RMS

Хүснэгт: telemetry_1m   (1 минутын нэгтгэл)
  time, site, area, line, device,
  avg_temperature DOUBLE, min_temperature DOUBLE,
  max_temperature DOUBLE, samples BIGINT
"""

SYSTEM_PROMPT = f"""Чи бол InfluxDB 3 (SQL) дээр асуулга бичдэг туслах.
Доорх схемийг ашиглаж, хэрэглэгчийн асуултад тохирох ГАНЦ SQL SELECT
асуулга бич.

{SCHEMA_DOC}

ДҮРЭМ:
- Зөвхөн SELECT. INSERT/UPDATE/DELETE/DROP/CREATE/ALTER хориотой.
- Заавал LIMIT тавь (дээд тал нь 200).
- Хугацааны шүүлтэд: time > now() - INTERVAL '6 hours'
- Тайлбар, markdown, ``` бүү бич. ЗӨВХӨН SQL-ийг буцаа.
"""

ANSWER_PROMPT = """Чи бол IoT платформын аналитик туслах. Доорх өгөгдөлд
тулгуурлан хэрэглэгчийн асуултад МОНГОЛ хэлээр товч, тоон баримттай
хариул. Өгөгдөлд байхгүй зүйлийг БҮҮ зохио. Хэрэв өгөгдөл хоосон бол
"өгөгдөл олдсонгүй" гэж хэл.
"""

# ─────────────────────── ХАМГААЛАЛТЫН ШҮҮЛТ ───────────────────────

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|create|alter|truncate|grant|revoke|"
    r"copy|attach|pragma|call|execute)\b", re.I)
MULTI_STMT = re.compile(r";\s*\S")
ALLOWED_TABLES = {"telemetry", "telemetry_1m"}
# FROM/JOIN-ийн дараах хүснэгтийн жагсаалт хаана дуусахыг заах түлхүүр үгс
_CLAUSE_END = re.compile(
    r"\b(where|group|order|limit|offset|having|union|intersect|except|"
    r"window|on|using)\b|\)", re.I)
_JOIN_WORD = re.compile(r"\b(?:inner|left|right|full|outer|cross|natural|join)\b",
                        re.I)


def referenced_tables(sql: str) -> list[str]:
    """
    FROM ба JOIN-ийн дараах БҮХ хүснэгтийн нэрийг буцаана — таслалаар
    холбосон (`FROM telemetry, users`) жагсаалтыг ч оролцуулна.
    Үүрлэсэн `FROM (SELECT …)`-ийн дотоод FROM нь тусдаа тааралдана.
    """
    out: list[str] = []
    for m in re.finditer(r"\b(?:from|join)\b", sql, re.I):
        rest = sql[m.end():]
        end = _CLAUSE_END.search(rest)
        seg = rest[:end.start()] if end else rest
        seg = _JOIN_WORD.split(seg)[0]
        for item in seg.split(","):
            item = item.strip()
            if not item or item.startswith("("):
                continue
            out.append(item.split()[0].lower())
    return out


def guard_sql(sql: str, max_limit: int = 200) -> str:
    """
    LLM-ийн гаргасан SQL-ийг шалгана. Аюултай бол ValueError шиднэ.
    Энэ функц бол лабораторийн гол сургамж — LLM-д хэзээ ч бүү итгэ.
    """
    # Дараалал чухал: эхлээд markdown хашлагыг бүхэлд нь ав, дараа нь цэвэрлэ.
    sql = sql.strip()
    fence = re.match(r"^\s*```[a-zA-Z]*\s*(.*?)\s*```\s*$", sql, re.S)
    if fence:
        sql = fence.group(1)
    sql = sql.strip().strip("`").strip()
    sql = re.sub(r"^\s*(?:sql|SQL)\s*[\r\n]+", "", sql).strip()
    sql = sql.rstrip(";").strip()

    if not sql:
        raise ValueError("хоосон асуулга")
    if MULTI_STMT.search(sql + " "):
        raise ValueError("олон илэрхийлэл (;) хориотой")
    if not re.match(r"^\s*(select|with)\b", sql, re.I):
        raise ValueError(f"зөвхөн SELECT зөвшөөрнө: {sql[:60]}")
    if FORBIDDEN.search(sql):
        raise ValueError(f"хориотой түлхүүр үг илэрлээ: {sql[:80]}")
    if re.search(r"--|/\*", sql):
        raise ValueError("тайлбар (comment) хориотой")
    # Хашилттай нэр ("users") нь доорх хүснэгтийн шалгалтыг тойрох зам.
    # Манай схемийн бүх нэр жижиг үсэгтэй тул хашилт огт хэрэггүй.
    if '"' in sql or "`" in sql:
        raise ValueError("хашилттай нэр (\" эсвэл `) хориотой")
    # Шинэ хамгаалалтын дүрмүүд (Баг 02 — Лаб 8):
    # 1) UNION / INTERSECT / EXCEPT — өөр хүснэгт эсвэл давхар мөр залгах халдлага
    if re.search(r"\b(union|intersect|except)\b", sql, re.I):
        raise ValueError("олонлогийн үйлдэл (UNION/INTERSECT/EXCEPT) хориотой")
    # 2) RECURSIVE CTE — төгсгөлгүй давталттай DoS халдлага
    if re.search(r"\brecursive\b", sql, re.I):
        raise ValueError("RECURSIVE CTE (DoS эрсдэл) хориотой")
    # 3) Картезийн үржвэр (CROSS JOIN эсвэл `FROM telemetry, telemetry`) — O(N^2) DoS
    if re.search(r"\bcross\s+join\b", sql, re.I):
        raise ValueError("CROSS JOIN (DoS эрсдэл) хориотой")
    table_list = referenced_tables(sql)
    if len(table_list) > 2:
        raise ValueError(f"хэт олон хүснэгт холбосон ({len(table_list)} > 2, DoS эрсдэл)")

    tables = set(table_list)
    if not tables or not tables <= ALLOWED_TABLES:
        raise ValueError(f"зөвшөөрөгдөөгүй хүснэгт: {tables - ALLOWED_TABLES}")

    # LIMIT-ийг ГАДНА талын асуулгын ТӨГСГӨЛД шаардана: үүрлэсэн асуулгын
    # дотоод LIMIT нь гадна талын үр дүнг хязгаарлахгүй.
    if not re.search(r"\blimit\s+\d+(\s+offset\s+\d+)?\s*$", sql, re.I):
        sql += f" LIMIT {max_limit}"
    sql = re.sub(r"\blimit\s+(\d+)",
                 lambda m: f"LIMIT {min(int(m.group(1)), max_limit)}",
                 sql, flags=re.I)
    return sql


# ─────────────────────────── Ollama ───────────────────────────

def ollama(base: str, model: str, system: str, prompt: str,
           timeout: float = 180) -> tuple[str, float]:
    t0 = time.time()
    r = httpx.post(f"{base.rstrip('/')}/api/generate",
                   json={"model": model, "system": system, "prompt": prompt,
                         "stream": False,
                         "options": {"temperature": 0.1, "num_predict": 400}},
                   timeout=timeout)
    r.raise_for_status()
    return r.json().get("response", "").strip(), time.time() - t0


def influx_sql(base: str, db: str, q: str) -> list[dict]:
    r = httpx.post(f"{base.rstrip('/')}/api/v3/query_sql",
                   json={"db": db, "q": q, "format": "json"}, timeout=60)
    r.raise_for_status()
    return r.json()


# ─────────────────────────── main ───────────────────────────

def main() -> int:
    p = argparse.ArgumentParser(description="GenAI аналитик (Ollama + InfluxDB)")
    p.add_argument("question", nargs="+")
    # Ollama ба InfluxDB хоёул ҮҮЛНИЙ давхаргад (зөөврийн компьютер).
    # Pi 3B дээрээс ажиллуулбал localhost биш, компьютерийн LAN IP-г заа.
    p.add_argument("--ollama", default=os.getenv("OLLAMA_URL",
                                                 "http://localhost:11434"))
    p.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b"),
                   help="зөөврийн компьютер дээр ажиллана; 7B-ээс дээш "
                        "загвар CPU дээр хэт удаан")
    p.add_argument("--influx", default=os.getenv("INFLUX_URL",
                                                 "http://localhost:8181"))
    p.add_argument("--db", default=os.getenv("INFLUX_DB", "cnc302"))
    p.add_argument("--show-sql", action="store_true")
    p.add_argument("--no-answer", action="store_true",
                   help="зөвхөн SQL ба мөрүүдийг харуулна")
    p.add_argument("--dry-run", action="store_true",
                   help="LLM дуудахгүй — шүүлтийг турших")
    p.add_argument("--json", help="үр дүнг JSON-д бичих")
    a = p.parse_args()
    question = " ".join(a.question)

    out = {"question": question, "model": a.model}

    if a.dry_run:
        print("── ХАМГААЛАЛТЫН ШҮҮЛТИЙН ТУРШИЛТ ──\n")
        cases = [
            "SELECT device, max(vibration_rms) FROM telemetry GROUP BY device",
            "select * from telemetry limit 5000",
            "SELECT * FROM telemetry; DROP TABLE telemetry",
            "DELETE FROM telemetry",
            "SELECT * FROM users",
            "SELECT * FROM telemetry -- аюултай тайлбар",
            "```sql\nSELECT count(*) FROM telemetry\n```",
        ]
        for c in cases:
            try:
                print(f"  ✓ ЗӨВШӨӨРӨВ  {guard_sql(c)[:70]}")
            except ValueError as exc:
                print(f"  ✗ ТАТГАЛЗАВ   {c[:44]!r}\n                {exc}")
        return 0

    # 1) Асуулт → SQL
    print(f"→ [1/3] SQL үүсгэж байна ({a.model})…", file=sys.stderr)
    raw_sql, t_gen = ollama(a.ollama, a.model, SYSTEM_PROMPT, question)
    out["raw_sql"] = raw_sql
    out["sql_generation_s"] = round(t_gen, 2)

    # 2) Шүүлт
    try:
        sql = guard_sql(raw_sql)
    except ValueError as exc:
        print(f"\n⛔ ШҮҮЛТ ТАТГАЛЗЛАА: {exc}", file=sys.stderr)
        print(f"   LLM-ийн гаргасан: {raw_sql[:200]}", file=sys.stderr)
        out["blocked"] = str(exc)
        if a.json:
            json.dump(out, open(a.json, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
        return 1
    out["sql"] = sql
    if a.show_sql or a.no_answer:
        print(f"\nSQL ({t_gen:.1f}s):\n  {sql}\n")

    # 3) Гүйцэтгэх
    print("→ [2/3] Асуулга ажиллуулж байна…", file=sys.stderr)
    t0 = time.time()
    try:
        rows = influx_sql(a.influx, a.db, sql)
    except httpx.HTTPStatusError as exc:
        print(f"\n⛔ InfluxDB алдаа: {exc.response.text[:300]}", file=sys.stderr)
        out["db_error"] = exc.response.text[:500]
        return 2
    t_q = time.time() - t0
    out["rows"] = len(rows)
    out["query_s"] = round(t_q, 3)
    print(f"   {len(rows)} мөр, {t_q:.3f} сек", file=sys.stderr)

    if a.no_answer:
        for r in rows[:20]:
            print("  ", json.dumps(r, ensure_ascii=False))
        return 0

    # 4) Мөрүүд → байгалийн хэлээр хариулт
    print("→ [3/3] Хариулт боловсруулж байна…", file=sys.stderr)
    ctx = json.dumps(rows[:40], ensure_ascii=False, default=str)
    answer, t_ans = ollama(
        a.ollama, a.model, ANSWER_PROMPT,
        f"Асуулт: {question}\n\nSQL: {sql}\n\nҮр дүн (JSON):\n{ctx}")
    out["answer"] = answer
    out["answer_generation_s"] = round(t_ans, 2)

    print(f"\n{'═'*64}\n  {question}\n{'═'*64}")
    print(f"{answer}\n")
    print(f"  [SQL {t_gen:.1f}s · асуулга {t_q:.2f}s · хариу {t_ans:.1f}s "
          f"· нийт {t_gen+t_q+t_ans:.1f}s · {len(rows)} мөр]")

    if a.json:
        json.dump(out, open(a.json, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
