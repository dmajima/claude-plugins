"""実績管理と報告書生成で共通の、集計前のスキーマ検査。"""

RESULT_STATUS = ("pass", "fail", "blocked", "skipped", "na")


def check_target(cases, results, reject):
    """同じケース ID が別の対象に属する場合の誤集計を防ぐ。"""
    left = cases.get("meta", {}).get("target")
    right = results.get("meta", {}).get("target")
    if not isinstance(left, str) or not left.strip() or left != right:
        reject("test-cases.yaml と test-results.yaml の meta.target を確認してください")
    return left


def check_deprecated(cases, reject):
    """省略のみ既定値 false とし、文字列や数値による論理削除を防ぐ。"""
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            reject(f"test-cases.yaml の cases[{index}] はマップである必要があります")
        if not isinstance(case.get("deprecated", False), bool):
            reject(f"test-cases.yaml の cases[{index}].deprecated には真偽値を指定してください")


def check_result_statuses(results, latest, reject):
    """両方に同じ誤記がある場合も検出するため、各値を独立に検査する。"""
    def check(entry, location):
        if not isinstance(entry, dict) or entry.get("status") not in RESULT_STATUS:
            reject(f"test-results.yaml の {location}.status は {' / '.join(RESULT_STATUS)} のいずれかです")

    for index, entry in enumerate(results):
        check(entry, f"results[{index}]")
    for case_id, entry in latest.items():
        check(entry, f"latest[{case_id}]")
