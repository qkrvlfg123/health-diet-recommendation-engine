#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""README 자료 표의 개수가 data/ 의 파일과 맞는지 대조.

실행:  python tests/check_doc_numbers.py
       python tests/check_doc_numbers.py --selftest   반대 방향 시험

왜 따로 있는가에 해당하는 설명
------------------------------
data_audit.py 와 repro_check.py 는 데이터 자체의 결측·중복·재실행 일치를 봅니다.
README 에 적어 둔 개수는 보지 않아, 2026-12-06 에 표의 숫자를 하나씩 틀리게
바꿔 보니 9개를 모두 놓쳤습니다. 표의 모든 줄에 (코드) 와 출처 파일이 적혀 있으므로
그 파일에서 다시 세어 맞춥니다.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
unchecked = []  # 대조할 값을 못 구한 항목
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)


def jload(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf-8") as fh:
        return json.load(fh)


def sheets(name):
    """xlsx 의 시트 수. openpyxl 이 없으면 None 을 돌려줍니다(터지지 않게).

    None 은 '확인 못 함' 이고 '통과' 가 아닙니다. main() 이 그 항목을 미확인으로 세고,
    하나라도 미확인이면 종료 코드 2 로 끝냅니다. 2026-12-07 에 CI 가 이 import 에서
    죽었는데(ModuleNotFoundError), 조용히 건너뛰게 고치면 README 의 시트 수가
    아무에게도 대조되지 않은 채 초록으로 남습니다. 그래서 CI 에 openpyxl==3.1.5 를
    설치하는 단계를 넣었고, 그래도 없는 환경에서는 미확인으로 드러나게 둡니다.
    """
    try:
        import openpyxl
    except ImportError:
        return None
    wb = openpyxl.load_workbook(os.path.join(ROOT, "data", name), read_only=True)
    try:
        return len(wb.sheetnames)
    finally:
        wb.close()


def pick(text, before, after, label):
    """before 와 after 사이의 정수를 꺼냅니다. 없거나 여러 번이면 실패로 남깁니다."""
    n = text.count(before)
    if n != 1:
        fails.append(f"{label}: 표식 '{before}' 가 {n}번 나옵니다(1번이어야 합니다)")
        return None
    tail = text.split(before, 1)[1]
    if after not in tail:
        fails.append(f"{label}: '{before}' 뒤에서 '{after}' 를 찾지 못했습니다")
        return None
    raw = tail.split(after, 1)[0].strip()
    try:
        return int(raw)
    except ValueError:
        fails.append(f"{label}: '{raw}' 를 정수로 읽지 못했습니다")
        return None


def value_cell(doc, label, source, name):
    """'| <label> |' 로 시작하고 출처 칸에 source 가 적힌 표 줄의 값 칸을 집어냅니다.

    같은 이름의 표 줄이 다른 표에도 있어(메뉴) 이름만으로는 가릴 수 없습니다. 출처
    파일명까지 맞추면 한 줄로 좁혀지고, README 가 출처를 제대로 적었는지도 같이 봅니다.
    """
    head = "| " + label + " |"
    hits = []
    for ln in doc.splitlines():
        if not ln.startswith(head):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 3 and source in cells[2]:
            hits.append(cells[1])
    if len(hits) != 1:
        fails.append(f"{name}: 이름 '{label}' + 출처 '{source}' 인 표 줄이 "
                     f"{len(hits)}줄 있습니다(1줄이어야 합니다)")
        return ""
    return hits[0]


def main():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
        doc = fh.read()

    supp = jload("rules_supplement.json")
    review = jload("rule_review.json")
    n_menu = len(jload("menu_dictionary.json"))
    n_dis = len(jload("disease_food_rules.json"))
    n_drug = len(jload("drug_food_rules.json"))
    n_dict = len(jload("drug_dictionary.json"))
    n_dis_add = len(supp["disease_rules_add"])
    n_drug_add = len(supp["drug_rules_add"])
    n_dict_add = len(supp["drug_dictionary_add"])
    n_src = len(jload("evidence_sources.json")["sources"])
    n_rev_d = len(review["disease_rules"])
    n_rev_r = len(review["drug_rules"])

    # 표 줄은 이름과 출처 파일로 가리고, 값 칸 안에서만 숫자를 읽습니다.
    rows = [
        ("원본 데이터셋 시트 수", "foodcourt_dataset_v4_3.xlsx", "", " (코드)",
         sheets("foodcourt_dataset_v4_3.xlsx"), "v4_3 시트 수"),
        ("문헌 검토 반영본 시트 수", "foodcourt_dataset_v4_4.xlsx", "", " (코드)",
         sheets("foodcourt_dataset_v4_4.xlsx"), "v4_4 시트 수"),
        ("메뉴", "menu_dictionary.json", "", "개 (코드)", n_menu, "메뉴 수"),
        ("원본 질환 규칙", "disease_food_rules.json", "", "개 (코드)", n_dis,
         "원본 질환 규칙"),
        ("원본 약물 규칙", "drug_food_rules.json", "", "개 (코드)", n_drug,
         "원본 약물 규칙"),
        ("원본 약물군", "drug_dictionary.json", "", "개 (코드)", n_dict, "원본 약물군"),
        ("추가한 질환 규칙", "rules_supplement.json", "", "개, R033", n_dis_add,
         "추가 질환 규칙"),
        ("추가한 약물 규칙", "rules_supplement.json", "", "개, DR018", n_drug_add,
         "추가 약물 규칙"),
        ("추가한 약물군", "rules_supplement.json", "", "개, RX017", n_dict_add,
         "추가 약물군"),
        ("근거 문헌", "evidence_sources.json", "", "건 (코드)", n_src, "근거 문헌"),
        ("원본 규칙 검토 기록", "rule_review.json", "", "개, 질환", n_rev_d + n_rev_r,
         "검토 기록 합"),
        ("원본 규칙 검토 기록", "rule_review.json", "개, 질환 ", " + 약물", n_rev_d,
         "검토 기록 질환"),
        ("원본 규칙 검토 기록", "rule_review.json", " + 약물 ", " (코드)", n_rev_r,
         "검토 기록 약물"),
        ("엔진이 쓰는 합계", "", "질환 규칙 ", "개, 약물 규칙", n_dis + n_dis_add,
         "합계 질환 규칙"),
        ("엔진이 쓰는 합계", "", "약물 규칙 ", "개, 약물군", n_drug + n_drug_add,
         "합계 약물 규칙"),
        ("엔진이 쓰는 합계", "", "약물군 ", "개, 메뉴", n_dict + n_dict_add,
         "합계 약물군"),
        ("엔진이 쓰는 합계", "", "메뉴 ", "개 (코드)", n_menu, "합계 메뉴"),
    ]
    # 같은 개수를 본문에서 한 번 더 적는 문장(xlsx 검증 절). 표만 고치고 본문을
    # 그대로 두면 문서 안에서 두 값이 어긋납니다.
    prose = [ln for ln in doc.splitlines()
             if ln.startswith("xlsx 에 쓰는 값은 엔진이 실제로 사용하는 값에서")]
    if len(prose) != 1:
        fails.append(f"xlsx 검증 문장이 {len(prose)}줄 있습니다(1줄이어야 합니다)")
    else:
        pl = prose[0]
        for before, after, want, name in (
                ("(질환 규칙 ", "개, 약물 규칙", n_dis + n_dis_add, "본문 질환 규칙"),
                ("개, 약물 규칙 ", "개, 약물군", n_drug + n_drug_add, "본문 약물 규칙"),
                ("개, 약물군 ", "개, 메뉴", n_dict + n_dict_add, "본문 약물군"),
                ("개, 메뉴 ", "개)", n_menu, "본문 메뉴")):
            got = pick(pl, before, after, name)
            ok(got == want, f"{name}: README {got} != 데이터 파일 {want}")

    for label_row, source, before, after, want, name in rows:
        cell = value_cell(doc, label_row, source, name)
        if not cell:
            ok(False, f"{name}: 값 칸을 집어내지 못했습니다")
            continue
        if want is None:
            # 대조할 값을 못 구한 항목(openpyxl 없음). 통과로 세지 않습니다.
            unchecked.append(name)
            continue
        got = pick(cell, before, after, name) if before else pick(
            "@@" + cell, "@@", after, name)
        ok(got == want, f"{name}: README {got} != 데이터 파일 {want}")

    if fails:
        print(f"README 개수 대조 실패 {len(fails)}건 / 검사 {checks}개")
        for f in fails:
            print("  -", f)
        return 1
    if unchecked:
        print(f"README 자료 표 {checks}개는 일치. 다만 {len(unchecked)}개 항목을 대조하지 못했습니다: {unchecked}")
        print("  openpyxl==3.1.5 를 설치하면 돕니다. 검사하지 않은 것을 통과로 적지 않으므로 종료 코드 2 로 끝냅니다.")
        return 2
    print(f"README 자료 표 {checks}개 전부 data/ 의 파일과 일치")
    return 0


def selftest():
    """README 숫자를 하나씩 틀리게 바꿔 이 검사가 실패로 끝나는지 봅니다."""
    import subprocess
    import shutil
    import tempfile
    cases = [
        ("| 원본 데이터셋 시트 수 | 22 ", "| 원본 데이터셋 시트 수 | 99 ", "v4_3 시트 수"),
        ("| 문헌 검토 반영본 시트 수 | 25 ", "| 문헌 검토 반영본 시트 수 | 99 ",
         "v4_4 시트 수"),
        ("| 메뉴 | 28개", "| 메뉴 | 99개", "메뉴 수"),
        ("| 원본 질환 규칙 | 32개", "| 원본 질환 규칙 | 99개", "원본 질환 규칙"),
        ("| 원본 약물 규칙 | 17개", "| 원본 약물 규칙 | 99개", "원본 약물 규칙"),
        ("| 원본 약물군 | 16개", "| 원본 약물군 | 99개", "원본 약물군"),
        ("| 추가한 질환 규칙 | 7개", "| 추가한 질환 규칙 | 9개", "추가 질환 규칙"),
        ("| 추가한 약물 규칙 | 7개", "| 추가한 약물 규칙 | 9개", "추가 약물 규칙"),
        ("| 추가한 약물군 | 2개", "| 추가한 약물군 | 9개", "추가 약물군"),
        ("| 근거 문헌 | 60건", "| 근거 문헌 | 99건", "근거 문헌"),
        ("| 원본 규칙 검토 기록 | 49개", "| 원본 규칙 검토 기록 | 99개", "검토 기록 합"),
        ("49개, 질환 32 + 약물 17", "49개, 질환 99 + 약물 17", "검토 기록 질환"),
        ("49개, 질환 32 + 약물 17", "49개, 질환 32 + 약물 99", "검토 기록 약물"),
        ("| 엔진이 쓰는 합계 | 질환 규칙 39개, 약물 규칙 24개, 약물군 18개, 메뉴 28개",
         "| 엔진이 쓰는 합계 | 질환 규칙 99개, 약물 규칙 24개, 약물군 18개, 메뉴 28개", "합계 질환 규칙"),
        ("| 엔진이 쓰는 합계 | 질환 규칙 39개, 약물 규칙 24개, 약물군 18개, 메뉴 28개",
         "| 엔진이 쓰는 합계 | 질환 규칙 39개, 약물 규칙 99개, 약물군 18개, 메뉴 28개", "합계 약물 규칙"),
        ("| 엔진이 쓰는 합계 | 질환 규칙 39개, 약물 규칙 24개, 약물군 18개, 메뉴 28개",
         "| 엔진이 쓰는 합계 | 질환 규칙 39개, 약물 규칙 24개, 약물군 99개, 메뉴 28개", "합계 약물군"),
        ("| 엔진이 쓰는 합계 | 질환 규칙 39개, 약물 규칙 24개, 약물군 18개, 메뉴 28개",
         "| 엔진이 쓰는 합계 | 질환 규칙 39개, 약물 규칙 24개, 약물군 18개, 메뉴 99개", "합계 메뉴"),
        ("(질환 규칙 39개", "(질환 규칙 99개", "본문 질환 규칙"),
        ("39개, 약물 규칙 24개, 약물군 18개, 메뉴 28개)",
         "39개, 약물 규칙 99개, 약물군 18개, 메뉴 28개)", "본문 약물 규칙"),
        ("약물군 18개, 메뉴 28개)", "약물군 99개, 메뉴 28개)", "본문 약물군"),
        ("메뉴 28개)", "메뉴 99개)", "본문 메뉴"),
    ]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    me = os.path.abspath(__file__)
    base = subprocess.run([sys.executable, me], capture_output=True, env=env, cwd=ROOT)
    if base.returncode != 0:
        print("기준 상태에서 이미 실패합니다. 시험이 뜻을 갖지 못합니다")
        print(base.stdout.decode("utf-8", "replace"))
        return 1
    src = os.path.join(ROOT, "README.md")
    caught = skipped = 0
    with tempfile.TemporaryDirectory() as td:
        bak = os.path.join(td, "README.md")
        shutil.copy2(src, bak)
        try:
            with open(src, encoding="utf-8") as fh:
                orig = fh.read()
            for a, b, label in cases:
                if orig.count(a) != 1:
                    print(f"  건너뜀  {label} ('{a[:28]}' 가 {orig.count(a)}번)")
                    skipped += 1
                    continue
                with open(src, "w", encoding="utf-8") as fh:
                    fh.write(orig.replace(a, b, 1))
                r = subprocess.run([sys.executable, me], capture_output=True,
                                   env=env, cwd=ROOT)
                hit = r.returncode != 0
                caught += hit
                print(f"  {'잡음  ' if hit else '못 잡음'}  {label}")
        finally:
            shutil.copy2(bak, src)
    want = len(cases) - skipped
    print(f"반대 방향 시험 {caught} / {want}")
    return 0 if caught == want and skipped == 0 else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main())
