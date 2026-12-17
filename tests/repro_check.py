"""재실행 일치 확인 - 같은 입력으로 두 번 돌려 같은 결과가 나오는지 봅니다.

실행
    python tests/repro_check.py                 # 저장소 루트에서
    python tests/repro_check.py --write-report  # tests/repro_report.md 를 갱신

표준 라이브러리만 씁니다. 네트워크가 필요하지 않습니다.

왜 두 번 돌리는지
    seed 를 박는 것이 목적이 아니라 "같은 입력에 같은 결과"가 목적입니다. 이 엔진은 난수를
    쓰지 않지만, 사전 순회 순서나 파일 경로가 출력에 섞이면 재실행에서 추천이 흔들립니다.
    그래서 두 번째 실행은 조건을 하나 바꿉니다 - PYTHONHASHSEED 를 다른 값으로 두고 작업
    폴더 경로도 다르게 합니다.

비교 범위
    recommend.py        가상 프로필 3개의 추천 결과
    consistency.py      메뉴사전과 엔진 결과의 일치 검사
    data_audit.py       데이터 점검
    review_report.py    문헌 검토 결과 표 (docs/rule_review.md 를 다시 만들어 커밋본과 대조)
    두 실행을 서로 비교하고, 저장소에 커밋된 결과 파일과도 대조합니다. 두 실행만 비교하면
    "둘 다 같은 식으로 틀린" 경우를 잡지 못합니다.

    build_xlsx.py       데이터셋 v4.4 xlsx 를 다시 만들어 커밋본과 부분 단위로 대조.
                        xlsx 는 zip 이고 생성 시각은 docProps/core.xml 에만 들어가므로,
                        그 부분을 빼면 바이트로 비교할 수 있습니다. openpyxl 이 없으면 건너뜁니다.

덮지 못하는 범위
    규칙 자체의 임상적 타당성은 재실행으로 확인할 수 없습니다. 문헌 검토 결과는
    docs/rule_review.md, 한계는 README 의 한계 절 참고.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]

# (스크립트, 인자, 커밋된 결과 파일 또는 None)
TARGETS = [
    ("recommend.py", [], ROOT / "demo_output.txt"),
    ("consistency.py", [], ROOT / "consistency_report.txt"),
    ("data_audit.py", [], ROOT / "data_audit.txt"),
]


def run(script, extra, cwd, hashseed):
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = str(hashseed)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run([sys.executable, str(ROOT / script), *extra], cwd=str(cwd), env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def norm(text):
    """줄 끝 공백과 개행 방식 차이를 지웁니다. 날짜 줄은 비교에서 뺍니다."""
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        line = line.rstrip()
        if "확인 날짜" in line or "생성 날짜" in line:
            continue
        lines.append(line)
    return "\n".join(lines).strip()



# ---------------------------------------------------------------- 이 검사의 역방향 시험


def _selftest_copy(dst):
    """git 이 추적하는 파일만 복사합니다."""
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"],
                         capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        raise RuntimeError("git ls-files 실패 - 저장소 안에서 실행해야 합니다")
    for rel in [r for r in out.stdout.split(chr(0)) if r]:
        src, tgt = ROOT / rel, dst / rel
        if not src.is_file():
            continue
        tgt.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, tgt)


def selftest():
    """일부러 고장 내고 이 검사가 미달을 내는지 봅니다.

    왜 필요한지
        이 검사가 "통과" 라고 적는 것만 봐서는 판정이 실제로 작동하는지 알 수 없습니다.
        2026-12-06 에 저장소 7개에서, 대조 도구가 두 번 똑같이 실패해도 통과로 적히거나
        커밋된 산출물과 어긋나도 참고 문구로만 남는 구멍이 드러났습니다. 이 저장소는 둘 다
        미달로 세고 있었는데, 그 사실을 지키는 시험이 없었습니다.

    대조(변조하지 않은 상태가 통과하는지)
        변조 없이 돌리는 것이 곧 대조이고 CI 가 그 실행을 이미 합니다. 그래서 여기서는
        변조한 쪽만 돌립니다.
    """
    def tamper_committed(d):
        """커밋된 추천 데모 출력의 한 줄을 바꿉니다 - 두 실행은 일치하고 커밋본과만 어긋납니다."""
        p = d / "demo_output.txt"
        lines = p.read_text(encoding="utf-8").split(chr(10))
        for i, line in enumerate(lines):
            if line.strip() and "확인 날짜" not in line and "생성 날짜" not in line:
                lines[i] = line + " (변조)"
                break
        p.write_text(chr(10).join(lines), encoding="utf-8")
        return "커밋된 demo_output.txt 한 줄에 글자를 더함"

    def tamper_review(d):
        """커밋된 규칙 검토 문서를 바꿉니다 - 다시 만든 결과와 어긋나야 합니다."""
        p = d / "docs" / "rule_review.md"
        p.write_text(p.read_text(encoding="utf-8") + chr(10) + "- 변조된 줄" + chr(10),
                     encoding="utf-8")
        return "커밋된 docs/rule_review.md 에 한 줄을 더함"

    def break_script(d):
        """대상 스크립트가 0 이 아닌 코드로 끝나게 합니다."""
        p = d / "data_audit.py"
        p.write_text("raise SystemExit(3)" + chr(10), encoding="utf-8")
        return "data_audit.py 를 종료 코드 3 으로 끝나게 바꿈"

    def shift_script(d):
        """출력이 조건에 따라 달라지게 합니다 - PYTHONHASHSEED 를 찍습니다."""
        p = d / "consistency.py"
        head = ["import os as _o",
                "print('HASHSEED', _o.environ.get('PYTHONHASHSEED'))"]
        p.write_text(chr(10).join(head) + chr(10), encoding="utf-8")
        return "consistency.py 가 PYTHONHASHSEED 를 찍고 끝나게 바꿈"

    cases = [
        ("H01 커밋된 데모 출력이 어긋남", tamper_committed, "커밋된 demo_output.txt 과 출력이 다름"),
        ("H02 커밋된 규칙 검토 문서가 어긋남", tamper_review, "커밋된 내용과 다름"),
        ("H03 스크립트가 0 이 아닌 코드로 끝남", break_script, "실패(코드 3)"),
        ("H04 출력이 조건에 따라 달라짐", shift_script, "두 실행의 출력이 다름"),
    ]
    results = []
    for name, mutate, expect in cases:
        d = Path(tempfile.mkdtemp(prefix="repro_selftest_"))
        try:
            _selftest_copy(d)
            what = mutate(d)
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = "0"
            p = subprocess.run([sys.executable, str(d / "tests" / "repro_check.py")],
                               cwd=str(d), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            said = expect in (p.stdout + p.stderr)
            ok = p.returncode != 0 and said
            why = f"종료 코드 {p.returncode} · {what}"
            if not said:
                why += f', 기대 문구 "{expect}" 가 출력에 없음'
            results.append((name, ok, why))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    print("=== 재실행 일치 검사의 역방향 시험 ===")
    print("변조한 사본에서 미달(종료 코드 0 아님)이 떠야 통과입니다.")
    print("")
    for name, ok, why in results:
        mark = "잡아냄" if ok else "놓침"
        print(f"  [{mark}] {name} - {why}")
    n = sum(1 for _, ok, _ in results if ok)
    print("")
    print(f"{n} / {len(results)} 통과")
    return 0 if n == len(results) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-report", action="store_true")
    ap.add_argument("--selftest", action="store_true",
                    help="이 검사 자체의 역방향 시험 - 일부러 고장 내고 미달이 뜨는지 봅니다")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    bad, report = [], []

    print("=== 재실행 일치 확인 ===")
    print(f"환경: python {sys.version.split()[0]} (표준 라이브러리만 사용)")

    for script, extra, committed in TARGETS:
        outs, codes = [], []
        for hashseed in ("0", "12345"):
            d = Path(tempfile.mkdtemp(prefix="repro_"))
            try:
                rc, so, se = run(script, extra, d, hashseed)
                codes.append(rc)
                outs.append(norm(so))
                if rc != 0:
                    bad.append(f"{script} 실패(코드 {rc})\n{se[-600:]}")
            finally:
                shutil.rmtree(d, ignore_errors=True)
        if len(outs) != 2:
            continue
        if outs[0] != outs[1]:
            bad.append(f"{script}: 두 실행의 출력이 다름")
            continue
        if committed is not None and committed.is_file():
            want = norm(committed.read_text(encoding="utf-8"))
            if want != outs[0]:
                bad.append(f"{script}: 커밋된 {committed.name} 과 출력이 다름")
            else:
                report.append(f"{script} - 두 실행 일치, 커밋된 {committed.name}"
                              f"({len(outs[0].splitlines())}줄)과도 일치")
        else:
            report.append(f"{script} - 두 실행 일치({len(outs[0].splitlines())}줄)")
        print(f"  {script} 완료")

    # review_report.py 는 docs/rule_review.md 를 덮어씁니다. 작업 폴더를 지키려고
    # 원본을 보관한 뒤 다시 만들어 보고, 끝나면 되돌립니다.
    md = ROOT / "docs" / "rule_review.md"
    # 바이트로 보관하고 바이트로 되돌립니다. 문자열로 왕복하면 윈도에서 개행이 CRLF 로
    # 바뀌어, 내용이 같은데도 작업 폴더가 변경된 것으로 보입니다.
    before_bytes = md.read_bytes() if md.is_file() else None
    before = before_bytes.decode("utf-8") if before_bytes is not None else None
    outs = []
    for hashseed in ("0", "12345"):
        rc, so, se = run("review_report.py", [], ROOT, hashseed)
        if rc != 0:
            bad.append(f"review_report.py 실패(코드 {rc})\n{se[-600:]}")
        outs.append((rc, norm(so), norm(md.read_text(encoding="utf-8")) if md.is_file() else ""))
    if len(outs) == 2 and (outs[0][1], outs[0][2]) != (outs[1][1], outs[1][2]):
        bad.append("review_report.py 의 산출이 조건에 따라 달라짐")
    elif outs:
        if before is not None and norm(before) != outs[0][2]:
            bad.append("docs/rule_review.md 를 다시 만들었더니 커밋된 내용과 다름")
        else:
            report.append("review_report.py - 두 실행 일치, 다시 만든 docs/rule_review.md 가 "
                          "커밋된 내용과 같음")
    if before is not None:
        md.write_bytes(before_bytes)   # 작업 폴더를 원래대로
    print("  review_report.py 완료")

    # build_xlsx.py - xlsx 를 다시 만들어 커밋본과 부분 단위로 대조
    xlsx = ROOT / "data" / "foodcourt_dataset_v4_4.xlsx"
    try:
        import openpyxl  # noqa: F401
        has_openpyxl = True
    except ImportError:
        has_openpyxl = False
    if not has_openpyxl:
        report.append("build_xlsx.py - openpyxl 이 없어 건너뜀")
    elif not xlsx.is_file():
        report.append("build_xlsx.py - 커밋된 xlsx 가 없어 건너뜀")
    else:
        import hashlib
        import zipfile

        def parts(path):
            with zipfile.ZipFile(path) as z:
                # docProps/core.xml 에만 생성·수정 시각이 들어갑니다
                return {n: hashlib.sha256(z.read(n)).hexdigest()
                        for n in sorted(z.namelist()) if n != "docProps/core.xml"}

        before = xlsx.read_bytes()
        want = parts(xlsx)
        got = []
        try:
            for hashseed in ("0", "12345"):
                rc, so, se = run("build_xlsx.py", [], ROOT, hashseed)
                if rc != 0:
                    bad.append(f"build_xlsx.py 실패(코드 {rc})\n{se[-600:]}")
                    break
                got.append(parts(xlsx))
            else:
                if got[0] != got[1]:
                    bad.append("build_xlsx.py: 두 실행의 xlsx 내용이 다름")
                elif got[0] != want:
                    off = [k for k in set(want) | set(got[0]) if want.get(k) != got[0].get(k)]
                    bad.append(f"build_xlsx.py: 커밋된 xlsx 와 {len(off)}개 부분이 다름 {off[:5]}")
                else:
                    report.append(f"build_xlsx.py - 두 실행 일치, 커밋된 "
                                  f"foodcourt_dataset_v4_4.xlsx 와 {len(want)}개 부분 전부 일치 "
                                  "(생성 시각이 들어가는 docProps/core.xml 은 비교에서 제외)")
        finally:
            xlsx.write_bytes(before)   # 작업 폴더를 원래대로
        print("  build_xlsx.py 완료")

    print("\n=== 결과 ===")
    for line in report:
        print("  " + line)
    if bad:
        print("\n=== 어긋난 항목 ===")
        for line in bad:
            print("  " + line)
        print(f"\n재실행 일치 실패 - {len(bad)}건")
    else:
        print("\n재실행 일치 확인됨")

    if args.write_report:
        from datetime import date
        out = ROOT / "tests" / "repro_report.md"
        lines = [
            "# 재실행 일치 확인 결과", "",
            f"확인 날짜 {date.today().isoformat()}. 생성 도구 `tests/repro_check.py`.",
            f"환경 Python {sys.version.split()[0]}, 표준 라이브러리만 사용.", "",
            "같은 입력으로 두 번 실행해 산출을 비교한 기록. 두 번째 실행은 조건을 하나 바꿈 - "
            "`PYTHONHASHSEED` 를 다른 값으로 두고 작업 폴더 경로도 다르게 둠. "
            "두 실행을 서로 비교하고, 커밋된 결과 파일과도 대조.", "",
            "## 비교 결과", "", *[f"- {line}" for line in report], "",
        ]
        if bad:
            lines += ["## 어긋난 항목", "", *[f"- {line}" for line in bad], ""]
        lines += [
            "## 덮지 못한 범위", "",
            "- xlsx 의 `docProps/core.xml` 은 생성·수정 시각이 들어가 재실행마다 달라지므로 "
            "비교에서 제외. 나머지 부분은 바이트로 비교합니다.",
            "- 규칙 자체의 임상적 타당성은 재실행으로 확인할 수 없습니다. 문헌 검토 결과는 "
            "`docs/rule_review.md`, 한계는 README 의 한계 절 참고.",
            "", ]
        out.write_text("\n".join(lines), encoding="utf-8")
        print(f"\n기록: {out}")

    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
