"""데이터 점검 - 규칙·사전·근거 파일의 결측, 중복, 끊긴 참조, 분포를 봅니다.

실행
    python data_audit.py              # 화면 출력
    python data_audit.py --write      # data_audit.txt 를 갱신

표준 라이브러리만 씁니다. 이 엔진의 입력은 사람이 손으로 채운 규칙 데이터라, 모델 데이터처럼
이상값 분포를 보는 대신 아래를 봅니다.

  1. 건수와 ID 중복
  2. 필수 항목의 결측(빈 문자열, "-", null 포함)
  3. 끊긴 참조 - 보완 규칙과 문헌 검토의 source_id(E0xx)가 evidence_sources.json 에 있는지,
     약물 규칙의 drug_id 가 약물사전에 있는지. 원본 규칙의 source_id(S0xx·DS0xx)는 원본
     xlsx 의 자체 번호이고 저장소에 그 목록이 없어 대조하지 않습니다(아래 4절에 건수만 적습니다).
     메뉴사전의 '관련 규칙' 열은 사람이 적은 설명문이라 문자열로 대조하지 않습니다 -
     엔진이 실제로 그 조합에 규칙을 적용하는지는 consistency.py 가 비교합니다.
  4. 분포 편향 - action, 근거수준, 확인수준이 한쪽에 몰려 있는지
  5. 키워드 정규식이 비어 있거나 모든 메뉴에 걸리는지

종료 코드 0 이면 끊긴 참조와 필수 결측이 없음, 1 이면 그 목록을 출력합니다.
분포는 판정하지 않고 숫자만 적습니다 - 치우침 자체는 결함이 아닙니다.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

EMPTY = {"", "-", "–", "없음", None}
REQUIRED = {
    "disease_food_rules": ["rule_id", "disease_id", "질환명", "action", "식품군/특성",
                           "근거 기반 이유", "근거수준", "source_id"],
    "drug_food_rules": ["drug_rule_id", "drug_id", "약물군(대표성분)", "action", "식품군/특성",
                        "근거 기반 이유", "근거수준", "source_id"],
    "drug_dictionary": ["drug_id", "약물군", "대표 성분(영문)"],
    "menu_dictionary": ["menu_id", "메뉴명", "food_tag"],
}
ID_FIELD = {"disease_food_rules": "rule_id", "drug_food_rules": "drug_rule_id",
            "drug_dictionary": "drug_id", "menu_dictionary": "menu_id"}


def load(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def is_empty(v):
    return v in EMPTY or (isinstance(v, str) and not v.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()

    out, bad = [], []
    base = {n: load(n) for n in REQUIRED}
    supp = load("rules_supplement")
    evidence = load("evidence_sources")
    review = load("rule_review")

    # 엔진이 실제로 읽는 집합 - 원본에 보완 파일을 덧씌운 것
    disease_rules = base["disease_food_rules"] + supp["disease_rules_add"]
    drug_rules = base["drug_food_rules"] + supp["drug_rules_add"]
    drugs = base["drug_dictionary"] + supp["drug_dictionary_add"]
    menus = base["menu_dictionary"]
    ev_ids = {s["id"] for s in evidence["sources"]}

    out.append("## 1. 건수와 ID 중복")
    out.append("")
    out.append("| 파일 | 건수 | 보완 추가 | 합계 | ID 중복 |")
    out.append("| --- | --- | --- | --- | --- |")
    for name, rows, added in [
        ("disease_food_rules", base["disease_food_rules"], len(supp["disease_rules_add"])),
        ("drug_food_rules", base["drug_food_rules"], len(supp["drug_rules_add"])),
        ("drug_dictionary", base["drug_dictionary"], len(supp["drug_dictionary_add"])),
        ("menu_dictionary", base["menu_dictionary"], 0),
    ]:
        field = ID_FIELD[name]
        allrows = rows + (supp["disease_rules_add"] if name == "disease_food_rules" else
                          supp["drug_rules_add"] if name == "drug_food_rules" else
                          supp["drug_dictionary_add"] if name == "drug_dictionary" else [])
        dup = [i for i, c in Counter(r[field] for r in allrows).items() if c > 1]
        out.append(f"| {name} | {len(rows)} | {added} | {len(allrows)} | "
                   f"{len(dup)}{(' ' + ', '.join(dup)) if dup else ''} |")
        if dup:
            bad.append(f"{name}: ID 중복 {dup}")
    out.append(f"| evidence_sources | {len(evidence['sources'])} | - | "
               f"{len(evidence['sources'])} | "
               f"{len(evidence['sources']) - len(ev_ids)} |")
    if len(evidence["sources"]) != len(ev_ids):
        bad.append("evidence_sources: id 중복")
    out.append("")

    out.append("## 2. 필수 항목 결측")
    out.append("")
    out.append('빈 문자열, "-", null 을 결측으로 셉니다.')
    out.append("")
    out.append("| 파일 | 항목 | 결측 건수 |")
    out.append("| --- | --- | --- |")
    anymiss = False
    for name, rows in [("disease_food_rules", disease_rules), ("drug_food_rules", drug_rules),
                       ("drug_dictionary", drugs), ("menu_dictionary", menus)]:
        for field in REQUIRED[name]:
            n = sum(1 for r in rows if is_empty(r.get(field)))
            if n:
                anymiss = True
                out.append(f"| {name} | {field} | {n} |")
                bad.append(f"{name}.{field}: 결측 {n}건")
    if not anymiss:
        out.append("| (전부) | (전부) | 0 |")
    out.append("")

    out.append("## 3. 끊긴 참조")
    out.append("")
    out.append("E0xx 를 가리키는 참조(보완 규칙, 문헌 검토)와 drug_id 참조만 대조합니다. 기준은")
    out.append("이 파일 머리말 3절 참고.")
    out.append("")
    broken = []
    drug_ids = {d["drug_id"] for d in drugs}

    def check_sources(rows, label):
        for r in rows:
            if not isinstance(r, dict):
                continue
            rid = r.get("rule_id") or r.get("drug_rule_id") or r.get("id") or r.get("대상")
            sid = r.get("source_id")
            if is_empty(sid):
                continue
            for one in str(sid).replace(",", "|").split("|"):
                one = one.strip()
                if one and one not in ev_ids:
                    broken.append(f"{label} {rid}.source_id -> {one} (evidence_sources 에 없음)")

    check_sources(supp["disease_rules_add"], "보완 질환규칙")
    check_sources(supp["drug_rules_add"], "보완 약물규칙")
    check_sources(supp["rules_not_created"], "만들지 않은 조합")
    check_sources(review.get("disease_rules", []), "검토 질환규칙")
    check_sources(review.get("drug_rules", []), "검토 약물규칙")
    for r in drug_rules:
        if r["drug_id"] not in drug_ids:
            broken.append(f"{r['drug_rule_id']}.drug_id -> {r['drug_id']} (약물사전에 없음)")
    # 문헌 검토가 원본 규칙 전부를 덮는지
    reviewed = {r["id"] for r in review.get("disease_rules", []) + review.get("drug_rules", [])
                if isinstance(r, dict) and "id" in r}
    origin_ids = {r["rule_id"] for r in base["disease_food_rules"]} | \
                 {r["drug_rule_id"] for r in base["drug_food_rules"]}
    missing_review = sorted(origin_ids - reviewed)
    if missing_review:
        broken.append(f"문헌 검토가 빠진 원본 규칙 {missing_review}")
    out.append(f"끊긴 참조 {len(broken)}건")
    out.append("")
    for b in broken:
        out.append(f"- {b}")
        bad.append(b)
    out.append("")

    out.append("## 4. 분포")
    out.append("")
    for label, rows, field in [("질환 규칙 action", disease_rules, "action"),
                               ("질환 규칙 근거수준", disease_rules, "근거수준"),
                               ("약물 규칙 action", drug_rules, "action"),
                               ("약물 규칙 근거수준", drug_rules, "근거수준")]:
        c = Counter(str(r.get(field, "(없음)")).strip() for r in rows)
        out.append(f"- {label}: " + " · ".join(f"{k} {v}" for k, v in sorted(c.items())))
    c = Counter()
    for s in evidence["sources"]:
        c[str(s.get("연구설계", "(없음)")).strip()] += 1
    out.append(f"- 근거 문헌 {len(evidence['sources'])}건의 연구설계: 서로 다른 표기 {len(c)}가지. "
               "가장 많은 다섯 가지 "
               + " · ".join(f"{k} {v}" for k, v in c.most_common(5)))
    out.append("  (연구설계는 문헌마다 자유 서술로 적어 두었습니다. 전체 목록은 "
               "`data/evidence_sources.json` 참고)")
    n_origin_src = sum(1 for r in base["disease_food_rules"] + base["drug_food_rules"]
                       if not is_empty(r.get("source_id")))
    out.append(f"- 원본 규칙 중 자체 번호(S0xx·DS0xx) source_id 가 있는 것: "
               f"{n_origin_src}/{len(base['disease_food_rules']) + len(base['drug_food_rules'])}"
               " (원본 xlsx 의 번호이고 저장소에 그 목록이 없어 대조하지 않음)")
    npmid = sum(1 for s in evidence["sources"] if not is_empty(s.get("pmid")))
    out.append(f"- 근거 문헌 중 PMID 가 있는 것: {npmid}/{len(evidence['sources'])}")
    jr = review.get("disease_rules", []) + review.get("drug_rules", [])
    if jr:
        c = Counter(str(r.get("판정", "(없음)")).strip() for r in jr if isinstance(r, dict))
        out.append(f"- 원본 규칙 문헌 검토 {len(jr)}건 판정: "
                   + " · ".join(f"{k} {v}" for k, v in c.most_common()))
    out.append("")

    out.append("## 5. 키워드 정규식")
    out.append("")
    empty_kw = [(r.get("rule_id") or r.get("drug_rule_id"))
                for r in disease_rules + drug_rules
                if is_empty(r.get("푸드코트 키워드 예시")) and is_empty(r.get("food_tag"))]
    out.append(f"- 키워드와 태그가 모두 비어 규칙이 걸릴 길이 없는 항목: {len(empty_kw)}건"
               + (f" {empty_kw}" if empty_kw else ""))
    if empty_kw:
        bad.append(f"키워드·태그가 모두 빈 규칙 {empty_kw}")
    menu_names = [m["메뉴명"] for m in menus]
    import re
    broad = []
    for r in disease_rules + drug_rules:
        kw = r.get("푸드코트 키워드 예시")
        if is_empty(kw):
            continue
        try:
            pat = re.compile(str(kw))
        except re.error:
            bad.append(f"{r.get('rule_id') or r.get('drug_rule_id')}: 정규식 오류 {kw!r}")
            continue
        hit = sum(1 for n in menu_names if pat.search(n))
        if hit == len(menu_names):
            broad.append(r.get("rule_id") or r.get("drug_rule_id"))
    out.append(f"- 메뉴사전의 모든 메뉴에 걸리는 키워드: {len(broad)}건"
               + (f" {broad}" if broad else ""))
    if broad:
        bad.append(f"모든 메뉴에 걸리는 키워드 {broad}")
    out.append("")

    from datetime import date
    text = "\n".join([
        "# 데이터 점검 결과", "",
        f"생성 도구 `data_audit.py`. 확인 날짜 {date.today().isoformat()}.", "",
        "엔진이 실제로 읽는 집합(원본 + `rules_supplement.json` 덧씌움) 기준.", "",
        *out,
        "## 판정", "",
        ("끊긴 참조와 필수 결측 없음." if not bad else
         "아래 항목을 고쳐야 함.\n\n" + "\n".join(f"- {b}" for b in bad)),
        "",
    ])
    print(text)
    if args.write:
        (ROOT / "data_audit.txt").write_text(text, encoding="utf-8")
        print(f"기록: {ROOT / 'data_audit.txt'}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
