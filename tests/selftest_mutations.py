"""
회귀 테스트의 역방향 시험

실행:  python tests/selftest_mutations.py      (추가 설치 없이 실행)

테스트가 27개 모두 통과한다는 사실만으로는 그 테스트가 무언가를 실제로 막고 있는지 알 수 없습니다.
이 스크립트는 코드와 규칙 데이터를 임시 폴더로 복사해 한 곳씩 일부러 어긋나게 바꾸고,
`tests/test_engine.py`를 그대로 돌려 **어긋남이 FAIL로 보고되는지** 확인합니다.
보고되지 않는 변경은 테스트가 덮지 못하는 범위이므로 표에 "덮이지 않음"으로 남깁니다.

원본 파일은 바꾸지 않습니다. 각 사례는 임시 폴더에서만 적용됩니다.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- 어긋나게 바꾸는 방법

def patch(tmp, rel, old, new):
    """소스 파일의 한 줄을 바꿉니다. 원본에 그 줄이 없으면 시험 자체가 틀린 것이므로 멈춥니다."""
    p = os.path.join(tmp, rel)
    with open(p, encoding="utf-8") as fh:
        src = fh.read()
    assert src.count(old) == 1, f"{rel}: 바꿀 대상을 1개 찾지 못했습니다 ({src.count(old)}개)"
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(src.replace(old, new))


def load(tmp, rel):
    with open(os.path.join(tmp, rel), encoding="utf-8") as fh:
        return json.load(fh)


def save(tmp, rel, obj):
    with open(os.path.join(tmp, rel), "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False)


def m_keyword_substring(tmp):
    """한 글자 키워드를 단어 끝 검사에서 포함 검사로 되돌린다(v2 버그 재현)."""
    patch(tmp, "recommend.py", "            if any(p.endswith(kw) for p in parts):", "            if kw in name:")


def m_allergy_off(tmp):
    """알레르기 하드 제외를 끕니다."""
    patch(tmp, "recommend.py", "        if allergen in tags:", "        if False and allergen in tags:")


def m_conditional_always(tmp):
    """검사 확인 없이도 조건부 제한을 적용합니다."""
    patch(tmp, "recommend.py", "                if not profile.ckd_lab_confirmed:", "                if False:")


def m_all_limits(tmp):
    """질환마다 제한 1개만 반영하는 규칙을 없애고 걸린 제한을 전부 더합니다."""
    patch(tmp, "recommend.py",
          "        for group in (limits, recos):\n            if group:\n                best = _pick(group)",
          "        for group in (limits, recos):\n            for best in group:")


def m_no_hold(tmp):
    """보류(HOLD) 등급을 없애고 바로 권장합니다."""
    patch(tmp, "recommend.py", '        tier = "HOLD" if deferred else "RECOMMENDED"', '        tier = "RECOMMENDED"')


def m_limit_weight(tmp):
    """제한 규칙의 MEDIUM 감점을 -3에서 -4로 바꿉니다."""
    patch(tmp, "recommend.py", 'LIMIT_WEIGHT = {"HIGH": -5, "MEDIUM": -3}', 'LIMIT_WEIGHT = {"HIGH": -5, "MEDIUM": -4}')


def m_recommend_weight(tmp):
    """권장 규칙의 HIGH 가점을 3에서 1로 바꿉니다."""
    patch(tmp, "recommend.py", 'RECOMMEND_WEIGHT = {"HIGH": 3, "MEDIUM": 2}', 'RECOMMEND_WEIGHT = {"HIGH": 1, "MEDIUM": 2}')


def m_sugar_rule_gets_soup_tag(tmp):
    """설탕 규칙(R007)에 국물 규칙(R001)의 태그를 붙인다 → 국물 메뉴에 설탕 문구가 붙어야 합니다."""
    tag = load(tmp, "data/rule_tag_map.json")
    tag["disease_rules"]["R007"] = list(tag["disease_rules"]["R001"])
    save(tmp, "data/rule_tag_map.json", tag)


def m_drop_supplement_rule(tmp):
    """문헌으로 보완한 규칙 R033(튀김-당뇨)을 지웁니다."""
    sup = load(tmp, "data/rules_supplement.json")
    before = len(sup["disease_rules_add"])
    sup["disease_rules_add"] = [x for x in sup["disease_rules_add"] if x.get("rule_id") != "R033"]
    assert len(sup["disease_rules_add"]) == before - 1, "R033 을 찾지 못했습니다"
    save(tmp, "data/rules_supplement.json", sup)


def m_evidence_level_up(tmp):
    """관찰 연구를 근거로 쓴 보완 규칙의 근거수준을 HIGH로 올립니다(연구설계 기준 위반)."""
    sup = load(tmp, "data/rules_supplement.json")
    ev = {e["id"]: e for e in load(tmp, "data/evidence_sources.json")["sources"]}
    weak = ("코호트", "관찰", "증례", "종설", "약동학", "전문가 합의", "근거등급 E", "조건부")
    for rule in sup["disease_rules_add"] + sup["drug_rules_add"]:
        design = ev[rule["source_id"].split("|")[0]]["연구설계"]
        if any(w in design for w in weak) and rule["근거수준"] == "MEDIUM":
            rule["근거수준"] = "HIGH"
            save(tmp, "data/rules_supplement.json", sup)
            return
    raise AssertionError("올릴 대상 규칙을 찾지 못했습니다")


def m_review_level_mismatch(tmp):
    """원본 규칙 검토표에서 판정은 '유지'로 두고 검토 근거수준만 올립니다."""
    rev = load(tmp, "data/rule_review.json")
    for x in rev["disease_rules"] + rev["drug_rules"]:
        if x.get("판정") == "유지" and x.get("검토_근거수준") == "MEDIUM":
            x["검토_근거수준"] = "HIGH"
            save(tmp, "data/rule_review.json", rev)
            return
    raise AssertionError("바꿀 대상 항목을 찾지 못했습니다")


def m_dictionary_adds_pair(tmp):
    """메뉴사전에만 (김치찌개, 통풍)을 적어 둡니다 → 엔진에 규칙이 없어 누락으로 잡혀야 합니다."""
    menu = load(tmp, "data/menu_dictionary.json")
    row = next(m for m in menu if m["메뉴명"] == "김치찌개")
    row["관련 질환 규칙"] = row["관련 질환 규칙"] + "|통풍"
    save(tmp, "data/menu_dictionary.json", menu)


def m_grape_keyword_back(tmp):
    """자몽 규칙(DR003) 키워드에 '포도주스'를 되돌려 넣습니다(원본 데이터의 오류).

    DR003 의 키워드는 원본이 아니라 rules_supplement.json 의 override 가 실제로 쓰이는 값입니다.
    처음에는 원본 파일을 바꿨는데 테스트가 잡아내지 못했고, 테스트의 빈틈이 아니라 시험이
    엉뚱한 파일을 건드린 것이었습니다. 실효 출처를 바꿔야 합니다.
    """
    sup = load(tmp, "data/rules_supplement.json")
    ov = sup["drug_rules_override"]["DR003"]
    ov["푸드코트 키워드 예시"] = ov["푸드코트 키워드 예시"] + "|포도주스"
    save(tmp, "data/rules_supplement.json", sup)


# (ID, 바꾼 내용, 적용 함수, 기대)  기대: "잡힘" = FAIL 1건 이상, "덮이지 않음" = 기록된 한계
CASES = [
    ("M01", "한 글자 키워드를 포함 검사로 되돌림", m_keyword_substring, "잡힘"),
    ("M02", "알레르기 하드 제외를 끔", m_allergy_off, "잡힘"),
    ("M03", "검사 확인 없이 조건부 제한 적용", m_conditional_always, "잡힘"),
    ("M04", "질환별 제한 1개 규칙을 없앰", m_all_limits, "잡힘"),
    ("M05", "보류(HOLD) 등급을 없앰", m_no_hold, "잡힘"),
    ("M06", "제한 MEDIUM 감점 -3 을 -4 로", m_limit_weight, "잡힘"),
    ("M07", "권장 HIGH 가점 3 을 1 로", m_recommend_weight, "잡힘"),
    ("M08", "설탕 규칙에 국물 태그를 붙임", m_sugar_rule_gets_soup_tag, "잡힘"),
    ("M09", "보완 규칙 R033 을 지움", m_drop_supplement_rule, "잡힘"),
    ("M10", "관찰 연구 근거 규칙을 HIGH 로 올림", m_evidence_level_up, "잡힘"),
    ("M11", "검토표의 판정과 근거수준을 어긋나게 함", m_review_level_mismatch, "잡힘"),
    ("M12", "메뉴사전에만 (김치찌개, 통풍)을 적음", m_dictionary_adds_pair, "잡힘"),
    ("M13", "자몽 규칙에 '포도주스' 키워드 복원", m_grape_keyword_back, "잡힘"),
]


# ---------------------------------------------------------------- 실행

def tracked_files():
    out = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    files = [f for f in out.stdout.splitlines() if f]
    if not files:   # git 없이 받은 사본
        files = [os.path.relpath(os.path.join(d, n), ROOT).replace(os.sep, "/")
                 for d, _, ns in os.walk(ROOT) for n in ns
                 if ".git" not in d and "__pycache__" not in d]
    return [f for f in files if os.path.isfile(os.path.join(ROOT, f))]


def make_copy(files):
    tmp = tempfile.mkdtemp(prefix="healthdiet_selftest_")
    for f in files:
        dst = os.path.join(tmp, f.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(os.path.join(ROOT, f), dst)
    return tmp


def run_tests(tmp):
    """임시 폴더에서 회귀 테스트를 돌리고 (FAIL 한 테스트 이름들, 전체 출력)을 돌려줍니다."""
    r = subprocess.run([sys.executable, os.path.join(tmp, "tests", "test_engine.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=tmp)
    return re.findall(r"^FAIL  (\S+)", r.stdout, re.M), r.stdout + r.stderr


def main():
    files = tracked_files()
    base = make_copy(files)
    try:
        failed, out = run_tests(base)
        if failed:
            print("바꾸지 않은 상태에서 이미 FAIL 이 있습니다. 먼저 그것을 고쳐야 합니다:", failed)
            print(out[-2000:])
            return 1

        rows = []
        for cid, desc, mutate, expect in CASES:
            tmp = make_copy(files)
            try:
                mutate(tmp)
                failed, out = run_tests(tmp)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            got = "잡힘" if failed else "덮이지 않음"
            rows.append((cid, desc, expect, got, failed))

        width = max(len(d) for _, d, *_ in rows)
        print("회귀 테스트 역방향 시험: 일부러 어긋나게 바꿨을 때의 결과\n")
        print(f"{'ID':4s} {'바꾼 내용':{width}s} {'기대':8s} {'관측':8s} 잡아낸 테스트")
        for cid, desc, expect, got, failed in rows:
            names = ", ".join(n.replace("test_", "") for n in failed[:3]) or "-"
            if len(failed) > 3:
                names += f" 외 {len(failed) - 3}개"
            print(f"{cid:4s} {desc:{width}s} {expect:8s} {got:8s} {names}")

        wrong = [r for r in rows if r[2] != r[3]]
        n_cov = sum(1 for r in rows if r[3] == "잡힘")
        print(f"\n{len(rows)}개 중 {n_cov}개를 테스트가 잡아냈습니다. 기대와 다른 사례 {len(wrong)}개.")
        for cid, desc, expect, got, _ in wrong:
            print(f"  - {cid} {desc}: 기대 {expect}, 관측 {got}")
        noted = [r for r in rows if r[2] == "덮이지 않음"]
        if noted:
            print("\n덮이지 않는 것으로 기록된 변경:")
            for cid, desc, expect, got, _ in noted:
                print(f"  - {cid} {desc}")
        return 1 if wrong else 0
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
