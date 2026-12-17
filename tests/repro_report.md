# 재실행 일치 확인 결과

확인 날짜 2026-12-06. 생성 도구 `tests/repro_check.py`.
환경 Python 3.14.5, 표준 라이브러리만 사용.

같은 입력으로 두 번 실행해 산출을 비교한 기록. 두 번째 실행은 조건을 하나 바꿈 - `PYTHONHASHSEED` 를 다른 값으로 두고 작업 폴더 경로도 다르게 둡니다. 두 실행을 서로 비교하고, 커밋된 결과 파일과도 대조.

## 비교 결과

- recommend.py - 두 실행 일치, 커밋된 demo_output.txt(223줄)과도 일치
- consistency.py - 두 실행 일치, 커밋된 consistency_report.txt(47줄)과도 일치
- data_audit.py - 두 실행 일치, 커밋된 data_audit.txt(51줄)과도 일치
- review_report.py - 두 실행 일치, 다시 만든 docs/rule_review.md 가 커밋된 내용과 같음
- build_xlsx.py - 두 실행 일치, 커밋된 foodcourt_dataset_v4_4.xlsx 와 47개 부분 전부 일치 (생성 시각이 들어가는 docProps/core.xml 은 비교에서 제외)

## 덮지 못한 범위

- xlsx 의 `docProps/core.xml` 은 생성·수정 시각이 들어가 재실행마다 달라지므로 비교에서 제외. 나머지 부분은 바이트로 비교합니다.
- 규칙 자체의 임상적 타당성은 재실행으로 확인할 수 없습니다. 문헌 검토 결과는 `docs/rule_review.md`, 한계는 README 의 한계 절 참고.
