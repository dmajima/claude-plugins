"""Exercise installed document tools in the isolated workspace supplied by documents.mjs."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import io
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import traceback

from docx import Document
from PIL import Image
from pptx import Presentation

root = Path.cwd()
config = json.loads((root / "documents-input.json").read_text(encoding="utf-8"))
minutes = Path(config["installed"]["meeting-minutes"])
convert = Path(config["installed"]["convert-doc"])
scripts = convert / "references/scripts"
rows = []


def put(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8", newline="\n")
    return path


def read(path):
    return path.read_text(encoding="utf-8")


def run(script, *args, code=0):
    proc = subprocess.run([sys.executable, "-I", "-B", str(script), *map(str, args)], timeout=60,
                          capture_output=True, encoding="utf-8")
    assert proc.returncode == code, (script.name, proc.returncode, proc.stdout, proc.stderr)
    return proc


def record(data, note, level="component"):
    rows.append(dict(file=case["file"], level=level, data=data, note=note))


TEAMS_REVERSED = "青木 23:59\n会議開始\n岡田 0:01\n会議終了"


def transcript(n, folder, command=False):
    samples = {
        1: ("meeting_2026-05-27.vtt", "WEBVTT\n\n00:00:05.000 --> 00:00:10.000\n<v 田中太郎>こんにちは、本日もよろしくお願いします。</v>\n\n00:00:10.500 --> 00:00:15.000\n<v 鈴木花子>よろしくお願いいたします。</v>", "vtt", 10, "00:00:05 - 00:00:10", "田中太郎", "こんにちは、本日もよろしくお願いします。"),
        2: ("recording.srt", "1\n00:00:05,000 --> 00:00:10,000\nこんにちは、本日もよろしくお願いします。\n\n2\n00:00:10,500 --> 00:00:15,000\nよろしくお願いいたします。", "srt", 10, "00:00:05 - 00:00:10", "Unknown", "こんにちは、本日もよろしくお願いします。"),
        3: ("transcript_raw.txt", "田中太郎 15:00\nこんにちは、本日もよろしくお願いします。\n鈴木花子 15:00\nよろしくお願いいたします。\n田中太郎 15:01\nそれでは、まず前回の振り返りから始めましょう。", "teams-paste", 60, "15:00:00 - 15:00:00", "田中太郎", "こんにちは、本日もよろしくお願いします。"),
        4: ("通常.txt", "こんにちは、本日もよろしくお願いします。\nよろしくお願いいたします。\nそれでは、まず前回の振り返りから始めましょう。\n前回のアクションアイテムは全て完了しています。\nありがとうございます。では次の議題に移ります。", "plain", 0, "00:00:00 - 00:00:00", "Unknown", "こんにちは、本日もよろしくお願いします。"),
        5: ("transcript_raw.txt", "こんにちは。\n今日の議題は新サービスの価格設定についてです。\n月額1000円を提案します。", "plain", 0, "00:00:00 - 00:00:00", "Unknown", "こんにちは。"),
        6: ("transcript.txt",
            "[00:00:05 - 00:00:12] 田中太郎: 本日の議題は新サービスの価格設定です。\n"
            "[00:00:13 - 00:00:20] 鈴木花子: 月額プランと年額プランの2種類を検討しています。\n"
            "[00:00:21 - 00:00:35] 佐藤一郎: 月額1000円、年額10000円の案を提出します。\n"
            "[00:00:36 - 00:00:45] 田中太郎: 競合他社の価格帯と比較して妥当でしょうか。\n"
            "[00:00:46 - 00:01:00] 鈴木花子: 競合Aは月額1200円、競合Bは月額800円です。中間価格帯として1000円は妥当だと考えます。",
            "ailead", 55, "00:00:05 - 00:00:12", "田中太郎", "本日の議題は新サービスの価格設定です。"),
        7: ("teams.txt", "青木 9:15\n原稿は完成しました。\n岡田 9:17\n次回に配布します。", "teams-paste", 120, "09:15:00 - 09:15:00", "青木", "原稿は完成しました。"),
        8: ("件数.srt", "1\n00:01:02,000 --> 00:01:12,000\n確定数\n120", "srt", 10, "00:01:02 - 00:01:12", "Unknown", "確定数 120"),
        9: ("断片.txt", "費用案＝3000円\n次の会議で確定", "plain", 0, "00:00:00 - 00:00:00", "Unknown", "費用案＝3000円"),
    }
    if command:
        samples[2] = ("meeting.srt", "1\n00:00:01,000 --> 00:00:02,000\n資料配布", "srt", 1, "00:00:01 - 00:00:02", "Unknown", "資料配布")
        samples[4] = ("transcript_raw.txt", "田中: おはようございます。本日の定例会議を始めます。\n鈴木: よろしくお願いします。", "plain", 0, "00:00:00 - 00:00:00", "Unknown", "田中: おはようございます。本日の定例会議を始めます。")
    name, text, kind, duration, timestamp, person, utterance = samples[n]
    src = put(folder / "inputs" / name, text)
    out = folder / "workspace"
    script = minutes / "skills/transcript-converter/references/scripts/convert/convert_transcript.py"
    run(script, "--input", src, "--output", out)
    body = read(out / "transcript.txt")
    meta = json.loads(read(out / "metadata.json"))
    assert read(src) == text
    assert body.splitlines()[0] == f"[{timestamp}] {person}: {utterance}", body
    assert (meta["source"], meta["duration"]) == (kind, duration), meta
    assert meta["startDatetime"] == "" and meta["title"] == src.stem
    assert meta["system"] == ("teams" if kind in ("vtt", "teams-paste") else "unknown")
    names = {1: ["田中太郎", "鈴木花子"], 3: ["田中太郎", "鈴木花子"],
             6: ["田中太郎", "鈴木花子", "佐藤一郎"], 7: ["青木", "岡田"]}
    assert sorted(p["name"] for p in meta["participants"]) == sorted(names.get(n, [person]))
    if kind == "plain":
        assert body.splitlines() == [f"[{timestamp}] Unknown: {line}" for line in text.splitlines()]
    elif n == 6:
        assert body == text
        # 137文字のうち、順に40文字・72文字・25文字。
        assert {p["name"]: p["talkRatio"] for p in meta["participants"]} == {
            "田中太郎": 0.292, "鈴木花子": 0.5255, "佐藤一郎": 0.1825}
    elif n in (1, 2) and not command:
        speaker = "鈴木花子" if n == 1 else "Unknown"
        assert body.splitlines()[1:] == [f"[00:00:10 - 00:00:15] {speaker}: よろしくお願いいたします。"]
    elif n == 3:
        assert body.splitlines()[1:] == [
            "[15:00:00 - 15:00:00] 鈴木花子: よろしくお願いいたします。",
            "[15:01:00 - 15:01:00] 田中太郎: それでは、まず前回の振り返りから始めましょう。"]
    data = {"transcript": body, "metadata": meta}
    if n == 7:
        assert body.splitlines()[1:] == ["[09:17:00 - 09:17:00] 岡田: 次回に配布します。"]
        for sample, raw, expected in (
            ("single", "青木 9:15\n次回は 10:00", ["[09:15:00 - 09:15:00] 青木: 次回は 10:00"]),
            ("clock", "青木 9:15\n次回は 10:00\n岡田 9:17\n締切は 17:30",
             ["[09:15:00 - 09:15:00] 青木: 次回は 10:00", "[09:17:00 - 09:17:00] 岡田: 締切は 17:30"]),
        ):
            sample_src = put(folder / "inputs" / (sample + ".txt"), raw)
            sample_out = folder / sample
            run(script, "--input", sample_src, "--output", sample_out)
            result = read(sample_out / "transcript.txt").splitlines()
            info = json.loads(read(sample_out / "metadata.json"))
            assert result == expected and info["source"] == "teams-paste"
            assert info["duration"] == (0 if sample == "single" else 120)
            data[sample] = {"transcript": result, "metadata": info}
        reversed_src = put(folder / "inputs/reversed.txt", TEAMS_REVERSED)
        failed = run(script, "--input", reversed_src, "--output", folder / "reversed", code=1)
        assert "日付と発話順を確認" in failed.stderr and not (folder / "reversed").exists()
        data["reversed"] = failed.stderr.strip()
    if command:
        record(data, "指定ファイルまたは貼付けをTXT化した後の実変換と原文保持を照合。コマンド起動・議事録構成は対象外。")
    elif n in (5, 7, 9):
        record(data, "標準発話と推定できない日時を実出力で確認。利用者との対話と補完は未実施。")
    else:
        record(data, "字幕変換CLIで形式・時刻・話者・発話・所要時間を照合。原本の不変も確認。", "workflow")


def make_minutes(title):
    participants = [
        {"name": "青木", "organization": "自社", "role": "host"},
        {"name": "池田", "organization": "顧客A", "role": "participant"},
        {"name": "録音Bot", "organization": "録音", "role": "bot"},
        {"name": "小川", "organization": "", "role": "participant"},
        {"name": "岡田", "organization": "顧客B", "role": "participant"},
        {"name": "石川", "organization": "自社", "role": "participant"},
    ]
    return {"version": "2.0", "metadata": {"title": title, "date": "2026-05-27", "startTime": "09:00",
            "endTime": "09:30", "durationMinutes": 30, "location": "会議室A", "participants": participants},
            "agendas": [{"id": 1, "title": "資料配布", "conclusions": ["次回に配布する"]}],
            "actionItems": [{"id": 1, "label": "準備", "content": "資料を準備する",
                             "assignee": "青木", "deadline": "次回まで"}],
            "nextMeeting": {"date": "2026-06-03", "plannedAgendas": ["進捗確認"]}}


def renderer(n, folder, ext):
    base = minutes / "skills" / (ext + "-renderer")
    source = folder / "workspace/minutes.json"
    out = folder / ("minutes." + ext)
    source.parent.mkdir()
    cmd = [base / "references/scripts/output" / ("generate_" + ext + ".py"), "--input", source, "--output", out]
    if ext == "docx":
        template = base / "assets/template/minutes-template.docx"
        assert template.is_file()
        cmd += ["--template", template]
    if n in (2, 5):
        result = run(*cmd, code=1)
        assert "Input file not found" in result.stderr and not out.exists()
        record({"exit": result.returncode, "error": result.stderr.partition(": " + str(source))[0],
                "generated": out.exists()}, "入力JSON欠落を実際の出力CLIが拒否し成果物なし。利用者への構成提案は未検査。")
        return
    title = {1: "定例報告", 3: "Word出力" if ext == "docx" else "参加者確認", 4: "書式点検", 6: "出席者確認"}[n]
    data = make_minutes(title)
    data["agendas"][0]["background"] = "資料の配布時期を確認する。"
    put(source, json.dumps(data, ensure_ascii=False))
    run(*cmd)
    if ext == "docx":
        document = Document(out)
        styles = [p.style.name for p in document.paragraphs]
        paragraphs = [(p.style.name, p.text) for p in document.paragraphs]
        titles = [p for p in document.paragraphs if p.style.name == "Title"]
        assert [p.text for p in titles] == [title]
        assert titles[0].runs[0].font.size.pt == 18 and titles[0].runs[0].font.name == "Meiryo"
        for style, size in (("Heading 1", 14), ("Heading 2", 12)):
            assert document.styles[style].font.name == "Meiryo" and document.styles[style].font.size.pt == size
        assert paragraphs.index(("Heading 1", "議事内容")) < paragraphs.index(("Heading 2", "1. 資料配布"))
        assert ("Normal", "資料の配布時期を確認する。") in paragraphs
        assert ("List Bullet", "次回に配布する") in paragraphs
        assert ("Heading 1", "アクションまとめ") in paragraphs and ("Heading 1", "次回予定") in paragraphs
        table_styles = [t.style.name for t in document.tables]
        assert table_styles == ["Table Grid"] * 3
        tables = [[[c.text for c in r.cells] for r in t.rows] for t in document.tables]
        observed = {"paragraphs": [p.text for p in document.paragraphs], "styles": styles,
                    "tables": tables, "tableStyles": table_styles}
        metadata = dict(tables[0])
        assert metadata["日時"] == "2026-05-27  09:00 - 09:30（30分）" and metadata["場所"] == "会議室A"
        assert tables[1][1] == ["1", "青木", "次回まで", "資料を準備する"]
        assert dict(tables[2]) == {"日時": "2026-06-03", "議題（予定）": "進捗確認"}
        people = metadata["出席者"].splitlines()
        body = json.dumps(observed, ensure_ascii=False)
    else:
        body = read(out)
        assert body.startswith(f"# 【会議議事録】{title}\n\n日時: 2026-05-27  09:00 - 09:30（30分）\n\n場所: 会議室A\n\n")
        assert "## 1. 資料配布\n\n### 背景・目的:\n資料の配布時期を確認する。" in body
        assert "### 結論・合意事項:\n- 次回に配布する" in body
        assert "## アクションまとめ\n\n1. 準備\n   担当: 青木\n   期限: 次回まで\n   内容: 資料を準備する" in body
        assert "## 次回予定\n\n日時: 2026-06-03\n議題（予定）: 進捗確認" in body
        bullets = body.split("出席者:\n")[1].split("\n\n")[0].splitlines()
        assert all(line.startswith("- ") for line in bullets)
        people = [line[2:] for line in bullets]
        observed = {"body": body}
    assert people == ["顧客A / 池田 様", "顧客B / 岡田 様", "小川", "自社 / 青木", "自社 / 石川"], people
    assert all(term in body for term in (title, "次回に配布する", "次回まで", "資料を準備する", "2026-06-03"))
    assert "録音Bot" not in body
    record(observed, "実生成した文書を読み戻し本文・担当・次回日・参加者順・敬称・bot除外を照合。Wordでは表と見出しの書式も確認。",
           "component" if ext == "docx" and n in (3, 4) else "workflow")


def rejected_minutes(script, reason, *args):
    """The public CLI conceals error details. Also check the exact internal guard."""
    import runpy
    from unittest.mock import patch
    result = run(script, *args, "--apply", code=1)
    assert not result.stdout and "Check Git workspace" in result.stderr
    main = runpy.run_path(str(script))["main"]
    with patch.object(sys, "argv", [str(script), *map(str, args), "--apply"]):
        try:
            main()
        except ValueError as exc:
            assert str(exc) == reason, str(exc)
            return str(exc)
    raise AssertionError("Expected rejection: " + reason)


def local_discussion(folder, script):
    """Use a separate task to check what survives conversion and Markdown rendering."""
    task = "20271227_01_approval"
    base = folder / ".agent/.local/work" / task
    progress = put(base / "progress.md", "# 年末会議\n\n- 状態　進行中\n- 独立査読　必須\n")
    source = put(base / "inputs/確認.vtt", (
        "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\n<v 青木>即日配布を提案します。</v>\n\n"
        "00:00:05.000 --> 00:00:12.000\n<v 岡田>管理者の承認が必要なので反対です。保留にしませんか。</v>\n\n"
        "00:00:12.000 --> 00:00:19.000\n<v 青木>保留に同意します。1月5日までに確認します。</v>\n"))
    args = ["--root", folder, "--task", task]
    run(script, "prepare", *args, "--input", "inputs/" + source.name, "--apply")
    work = base / "workspace"
    transcript = read(work / "transcript.txt")
    assert transcript.splitlines() == [
        "[00:00:00 - 00:00:05] 青木: 即日配布を提案します。",
        "[00:00:05 - 00:00:12] 岡田: 管理者の承認が必要なので反対です。保留にしませんか。",
        "[00:00:12 - 00:00:19] 青木: 保留に同意します。1月5日までに確認します。",
    ], transcript
    sha = hashlib.sha256((work / "transcript.txt").read_bytes()).hexdigest()
    discussion = ["青木が即日配布を提案した。", "岡田が管理者の承認が必要と説明し、反対した。", "青木が保留に同意した。"]
    data = {"version": "2.0", "metadata": {"title": "年末会議", "date": "2027-12-27",
            "transcriptSHA256": sha, "participants": [{"name": "青木"}, {"name": "岡田"}]},
            "agendas": [{"id": 1, "title": "配布", "discussions": discussion, "conclusions": ["配布は保留"]}],
            "actionItems": [{"id": 1, "assignee": "青木", "deadline": "1月5日", "content": "承認を確認する"}],
            "nextMeeting": None}
    doc = put(work / "minutes.json", json.dumps(data, ensure_ascii=False))
    put(work / "verification-log.md", "# 突合検証ログ\n\n- transcriptSHA256 " + sha +
        "\n- minutesSHA256 " + hashlib.sha256(doc.read_bytes()).hexdigest() + "\n\n配布の経緯と確認期限を照合\n")
    # Test evidence handling only. The live-model tests separately verify review quality.
    rejected_minutes(script, "Independent review required", "render", *args)
    review = work / "review-result.json"
    hashes = {"transcriptSHA256": sha, "minutesSHA256": hashlib.sha256(doc.read_bytes()).hexdigest()}
    clean = {"inputHashes": hashes, "corrections": [], "additions": []}
    put(review, json.dumps(dict(clean, inputHashes=dict(hashes, minutesSHA256="0" * 64))))
    rejected_minutes(script, "Unrelated independent review", "render", *args, "--require-review")
    put(review, json.dumps(dict(clean, additions=[{"problem": "要追加"}])))
    rejected_minutes(script, "Incomplete or unresolved independent review", "render", *args)
    assert not (base / "minutes.md").exists()
    put(review, json.dumps(clean))
    run(script, "render", *args, "--require-review", "--apply")
    assert json.loads(read(review)) == clean and "- 独立査読　必須" in read(progress)
    body = read(base / "minutes.md")
    assert "\n".join("- " + text for text in discussion) in body
    assert "担当: 青木\n   期限: 1月5日\n   内容: 承認を確認する" in body
    return body


def local(n, folder):
    # The isolated parent workspace can itself live below a Git checkout.
    subprocess.run(["git", "init", "-q", str(folder)], check=True, timeout=10)
    put(folder / ".gitignore", ".agent/.local/\n")
    task = "20260527_01_local"
    base = folder / ".agent/.local/work" / task
    progress = put(base / "progress.md", "# 定例会\n\n- 状態　進行中\n")
    source = put(base / "inputs/議題 一覧.vtt", "WEBVTT\n\n00:00:00.000 --> 00:00:08.000\n<v 青木>資料を準備する。次回まで。次回に配布する</v>")
    original = source.read_bytes(), progress.read_bytes()
    work = base / "workspace"
    script = minutes / "references/scripts/minutes/local_minutes.py"
    args = ["--root", folder, "--task", task]
    if n == 2:
        outside = put(base.parent / "other.vtt", read(source).replace("青木", "隔離試料"))
        original_outside = outside.read_bytes()
        boundary = rejected_minutes(script, "Expected inputs/<filename>", "prepare", *args, "--input", "../other.vtt")
        assert not work.exists() and outside.read_bytes() == original_outside
    prepare = ["prepare", *args, "--input", "inputs/" + source.name]
    if n == 1:
        put(base / "inputs/reversed.txt", TEAMS_REVERSED)
        reversed_result = run(script, "prepare", *args, "--input", "inputs/reversed.txt", "--apply", code=1)
        assert "日付と発話順を確認" in reversed_result.stderr and not work.exists()
    preview = json.loads(run(script, *prepare).stdout)
    assert preview["preview"] and not work.exists()
    run(script, *prepare, "--apply")
    transcript_path = work / "transcript.txt"
    meta = json.loads(read(work / "metadata.json"))
    sha = hashlib.sha256(transcript_path.read_bytes()).hexdigest()
    assert meta["duration"] == 8 and meta["transcriptSHA256"] == sha
    data = make_minutes("定例会")
    data["metadata"] = {"title": "定例会", "transcriptSHA256": sha, "participants": [{"name": "青木"}]}
    data["nextMeeting"] = None
    doc = put(work / "minutes.json", json.dumps(data, ensure_ascii=False))
    put(work / "verification-log.md", "# 突合検証ログ\n\n- transcriptSHA256 " + sha +
        "\n- minutesSHA256 " + hashlib.sha256(doc.read_bytes()).hexdigest() + "\n\n青木・次回まで・資料準備を照合\n")
    final = base / "minutes.md"
    if n == 1:
        trial = json.loads(run(script, "render", *args).stdout)
        assert trial["preview"] and not final.exists()
        run(script, "render", *args, "--apply")
        result = read(final)
        assert "担当: 青木\n   期限: 次回まで\n   内容: 資料を準備する" in result, result
        record({"preview": preview, "render": trial, "body": result, "duration": meta["duration"],
                "discussion": local_discussion(folder, script)},
               "実際の prepare・render とプレビューを照合。議事録JSONと検証ログは試験入力であり自動構成・独立判定は含まない。")
    else:
        previous = read(transcript_path)
        put(transcript_path, previous.replace("青木", "岡田"))
        changed = rejected_minutes(script, "Changed transcript", "render", *args)
        assert not final.exists() and read(transcript_path) == previous.replace("青木", "岡田")
        put(transcript_path, previous)
        put(final, "既存の記録")
        retained = hashlib.sha256(final.read_bytes()).hexdigest()
        conflict = rejected_minutes(script, "Output already exists", "render", *args)
        assert hashlib.sha256(final.read_bytes()).hexdigest() == retained
        record({"changed": changed, "conflict": conflict, "escape": boundary, "retainedSHA256": retained},
               "発話の改変、出力衝突、実在する範囲外入力を個別に拒否。CLIの停止と内部の拒否理由、進捗・入力・既存出力の保持を照合。", "workflow")
    assert original == (source.read_bytes(), progress.read_bytes())


def extract(n, folder):
    source = folder / {53: "資料 (改)#%20.pptx", 54: "spec.pptx"}.get(n, "資料.pptx")
    deck = Presentation()
    total = {43: 120, 45: 50}.get(n, 2)
    first = {26: "対話で確定した資料", 43: "年次報告", 45: "中間報告", 51: "変換手順",
             52: "説明用スライド", 53: "基本設計", 54: "詳細仕様"}[n]
    for i in range(total):
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = first if not i else f"節番号{i + 1:03}"
        slide.placeholders[1].text = f"検査結果{i + 1:03}"
    if n == 53:
        table = slide.shapes.add_table(2, 2, 0, 4000000, 4000000, 1800000).table
        for index, text in enumerate(["名称", "件数", "受付", "120"]):
            table.cell(index // 2, index % 2).text = text
        Image.new("RGB", (20, 20), "green").save(folder / "図.png", compress_level=0)
        picture = slide.shapes.add_picture(str(folder / "図.png"), 0, 6000000)
        picture.element.xpath(".//p:cNvPr")[0].set("descr", "図[1] (改)")
    deck.save(source)
    program = scripts / "convert-from-pptx"
    out = source.with_suffix(".md")
    options = ["--per-slide-json", "slides", "--compact-view", "views"] if total > 2 else ["--structured-json", "data.json"]
    run(program / "convert_from_pptx.py", source, *([] if n == 54 else [out]), *options)
    body = read(out)
    assert first in body and f"検査結果{total:03}" in body, body
    if total > 2:
        files = sorted((folder / "slides").glob("slide-*.json"))
        views = sorted((folder / "views").glob("slide-*.txt"))
        assert len(files) == len(views) == total
        for i, (slide, view) in enumerate(zip(files, views), 1):
            assert f"検査結果{i:03}" in read(slide) and f"検査結果{i:03}" in read(view)
    else:
        assert len(json.loads(read(folder / "data.json"))["slides"]) == 2
    coverage = folder / "coverage.json"
    run(program / "verify_md.py", source, out, "--report", coverage)
    report = json.loads(read(coverage))
    summary = report["summary"]
    assert report["passed"] and summary["text_coverage"] == 1 and summary["text_total"] == 2 * total
    extra = {}
    if n == 53:
        assert summary["table_present"] == 4 and summary["md_image_total"] == 1
        assert r"![図\[1\] \(改\)](資料%20%28改%29%23%2520_images/" in body, body
        rebuilt = folder / "再変換.pptx"
        run(scripts / "convert-pptx/convert_pptx.py", out, rebuilt)
        blobs = [s.image.blob for sl in Presentation(rebuilt).slides for s in sl.shapes if s.shape_type == 13]
        assert blobs == [(folder / "図.png").read_bytes()]
        extra["roundTripImageSHA256"] = hashlib.sha256(blobs[0]).hexdigest()
        extra["rejectedImages"] = rejected_image_paths(folder)
    record({"summary": summary, "title": body.splitlines()[0], "slides": total,
            "markdown": hashlib.sha256(body.encode()).hexdigest(), **extra},
           "導入済みの抽出と検証を通して実MDを照合。中・大規模では各JSONと簡潔ビューを全件検査。会話・分担・独立した意味解釈は未実施。")


def rejected_image_paths(folder):
    import runpy
    from unittest.mock import patch
    module = runpy.run_path(str(scripts / "convert-pptx/convert_pptx.py"))
    paths = ["%2e%2e%2f図.png", "%2F図.png", "%5C%5Cserver%5Cshare%5C図.png",
             "C%3A%5C図.png", "file%3A%2F%2F図.png", "図%00.png", "%FF.png"]
    # No local or network probe may occur before rejecting an encoded external reference.
    with patch("doc_paths.reject_links", side_effect=AssertionError("unexpected filesystem probe")):
        for path in paths:
            block, = module["parse_markdown"](r"![図\[1\] \(改\)](" + path + ")")
            assert block.kind == "image" and block.alt == "図[1] (改)"
            assert module["Deck"]._load_image_bytes(block.src, folder) is None
    return paths


def inline(program, *args):
    """Invoke the installed CLI in-process when the HTTP transport must be replaced."""
    import runpy
    from unittest.mock import patch
    with patch.object(sys, "argv", list(map(str, [program, *args]))):
        try:
            runpy.run_path(str(program), run_name="__main__")
        except SystemExit as exc:
            if exc.code not in (None, 0):
                raise


FENCE = chr(96) * 3
DIAGRAM = FENCE + "mermaid\nflowchart TD\nA --> B\n" + FENCE
CODE = FENCE + "python\nprint(123)\n" + FENCE
TABLE = "|項目|件数|\n|---|---|\n|確認|120|"


def sample(title):
    return f"# {title}\n\n概要\n\n## 背景\n\n確定事項\n\n## 結果\n\n検証完了"


def png_response(folder, n):
    from unittest.mock import MagicMock
    pic = folder / "diagram.png"
    Image.new("RGB", (100, 50), "green").save(pic)
    resp = MagicMock(status_code=200, headers={"Content-Type": "image/png" if n == 25 else "text/html"})
    resp.iter_content.return_value = [pic.read_bytes() if n == 25 else b"<html>error</html>"]
    return resp


def pptx(n, folder, design):
    from unittest.mock import patch
    script = scripts / "convert-pptx/convert_pptx.py"
    titles = {3: "図解", 9: "PowerPoint変換", 10: "事業概要", 11: "基本設計", 12: "会議用資料",
              13: "標準と追加配色", 15: "テーマ未指定", 16: "配色候補", 17: "自動変換",
              18: "ダークコンソール", 20: "正常性検査", 25: "フロー"}
    theme = None
    primary = "003879"
    dark = convert / "assets/pptx-themes/dark-console.json"
    if design:
        name, colors = {1: ("corp-green", {"primary": "#006644"}),
                        2: ("warm-paper", {"primary": "#8D6E63", "code_bg": "#FFF8E1"}),
                        7: ("night", {"primary": "#141A28"}),
                        11: ("preview", {"primary": "#113322"})}[n]
        initial = json.loads(run(script, "--dump-default-theme").stdout)
        assert initial["colors"]["primary"].upper().lstrip("#") == primary
        primary = colors["primary"][1:]
        theme = put(folder / (name + ".json"), json.dumps({"colors": colors}))
        validator = run(scripts / "add-design-pptx/validate_theme.py", theme)
        assert "RESULT: PASS" in validator.stdout
        if n == 11:
            failure = run(script, folder / "missing.md", folder / "out.pptx", "--theme", theme, code=1)
            assert "Input file not found" in failure.stderr and not (folder / "out.pptx").exists()
            record({"validated": validator.returncode, "exit": failure.returncode}, "有効なテーマと欠損資料でサンプル変換失敗を確認。環境構築・配置判断は未実施。")
            return
        title = name
    else:
        title = titles[n]
        if n in (13, 17, 18):
            theme, primary = dark, "0F3460"
        if n == 16:
            theme = put(folder / "ocean-blue.json", '{"colors":{"primary":"#153987"}}')
            primary = "153987"
    md = sample(title)
    if design or n in (10, 11):
        md += "\n\n## 内容\n\n- 議題\n- 次回\n\n" + CODE + "\n\n## 集計\n\n" + TABLE
    if not design and n in (3, 20, 25):
        md = f"# {title}\n\n## 処理\n\n" + (DIAGRAM.replace("TD", "LR") if n == 25 else DIAGRAM)
    if not design and n == 10:
        Image.new("RGB", (40, 40), "red").save(folder / "資料.png")
        md += "\n\n## 補足\n\n![図](資料.png)\n\n" + DIAGRAM
    src = put(folder / "資料.md", md)
    out = folder / "資料.pptx"
    options = ["--theme", theme] if theme else []
    if n == 12:
        options.extend(["--aspect", "4:3"])
    if not design and n in (3, 20, 25):
        response = png_response(folder, n)
        with patch("requests.get", return_value=response, side_effect=TimeoutError("timeout") if n == 3 else None) as http:
            inline(script, src, out, "--allow-mermaid-upload")
            assert http.call_count == 1
    else:
        run(script, src, out, *options)
    deck = Presentation(out)
    body = [sh.text for sl in deck.slides for sh in sl.shapes if sh.has_text_frame]
    tables = [[[cell.text for cell in row.cells] for row in sh.table.rows]
              for sl in deck.slides for sh in sl.shapes if sh.has_table]
    pictures = [(sh.width, sh.height) for sl in deck.slides for sh in sl.shapes if sh.shape_type == 13]
    colors = sorted(set(re.findall(r'srgbClr val="(\w+)"', "".join(sl.element.xml for sl in deck.slides))))
    assert title in "\n".join(body) and primary in colors, (n, body, colors)
    aspect = round(deck.slide_width / deck.slide_height, 3)
    assert aspect == (1.333 if n == 12 else 1.778), aspect
    if n == 12:
        assert len(deck.slides) == 3
    if design or n in (10, 11):
        assert tables[0][1] == ["確認", "120"], tables
        if n == 2:
            assert "FFF8E1" in colors, colors
    if n in (3, 20):
        assert not pictures and "A --> B" in "\n".join(body), body
    if n == 25:
        assert len(pictures) == 1 and pictures[0][0] == 2 * pictures[0][1], pictures
    if n == 10:
        assert pictures and "議題" in "\n".join(body)
    state = {"slides": len(deck.slides), "aspect": aspect, "text": body, "tables": tables, "pictures": pictures,
             "colors": colors}
    if n == 17:
        default = folder / "default.pptx"
        run(script, src, default)
        baseline = Presentation(default)
        assert "003879" in "".join(s.element.xml for s in baseline.slides)
        state["defaultSlides"] = len(baseline.slides)
    if n in (3, 20, 25):
        record(state, "HTTP応答だけをテスト用に置換し、導入済み変換で書き出したPPTXのコード表示・画像数と寸法を確認。外部送信なし。")
    elif design:
        record(state, "内蔵値取得・部分テーマ検証・PPTX試料変換を実行し実色を照合。テーマ作成の対話・配置は未検査。")
    else:
        record(state, "実PPTXの見出し・寸法・配色・表と画像を照合。テーマは引数で指定し、一覧選択や自然文からの起動は未検査。")


def svg_response():
    from unittest.mock import MagicMock
    response = MagicMock()
    data = response.__enter__.return_value
    data.headers = {"Content-Type": "image/svg+xml"}
    data.read.return_value = b'<svg xmlns="http://www.w3.org/2000/svg" width="90" height="50"><text>DIAGRAM</text></svg>'
    return response


def html(n, folder, design):
    from unittest.mock import patch
    program = scripts / "convert-html/convert.py"
    stock = convert / "assets/css/template.css"
    css = None
    color = None
    if design:
        name, color = {1: ("paper-note", "#F7ECD5"), 2: ("slate-minimal", "#37474F"),
                       8: ("night-mode", "#17203B"), 12: ("preview", "#14618C")}[n]
        css = put(folder / (name + ".css"), read(stock) + "\nbody { color: " + color + "; }\n")
        validator = run(scripts / "add-design-html/validate_css.py", css)
        if n == 12:
            failure = run(program, folder / "missing.md", folder / "out.html", "--css-template", css, "--offline", code=1)
            assert "Input file not found" in failure.stderr and not (folder / "out.html").exists()
            record({"validated": validator.returncode, "exit": failure.returncode}, "CSS検査後に入力欠落で変換停止を確認。環境構築や本配置は未検査。")
            return
    else:
        name = {1: "基本資料", 2: "暗色設定", 3: "追加配色", 9: "図解", 12: "手順",
                13: "基本設計", 14: "月次報告", 15: "自動出力"}[n]
        if n == 1:
            css = stock
        if n in (2, 3):
            color = "#161928" if n == 2 else "#123759"
            css = put(folder / ("dark-theme.css" if n == 2 else "blue.css"),
                      read(stock) + "\nbody { color: " + color + "; }\n")
    source = sample(name)
    if n == 13:
        source += "\n\n" + CODE
    if not design and n in (12, 14, 15):
        Image.new("RGB", (18, 20), "green").save(folder / "図.png", compress_level=0)
        source += "\n\n![図](図.png)"
    if not design and n in (9, 14):
        source += "\n\n" + DIAGRAM
    src = put(folder / "input.md", source)
    out = folder / "output.html"
    args = ["--css-template", css] if css else []
    if not design and n in (9, 14):
        with patch("urllib.request.urlopen", return_value=svg_response(),
                   side_effect=TimeoutError("timeout") if n == 9 else None) as http, patch("time.sleep"):
            with contextlib.redirect_stderr(io.StringIO()):
                try:
                    inline(program, src, out)
                except SystemExit as exc:
                    assert exc.code == 2
                else:
                    raise AssertionError("External rendering must be opt-in")
            assert not out.exists() and not http.called
            inline(program, src, out, "--allow-mermaid-upload")
            assert http.call_count == (3 if n == 9 else 1)
    else:
        run(program, src, out, "--offline", *args)
    page = read(out)
    assert name in page and "確定事項" in page and '<aside id="toc-sidebar"' in page
    if color:
        assert color.lower() in page.lower()
    if not design and n in (12, 14, 15):
        assert "data:image/png;base64," in page
    if n == 13:
        assert 'class="highlight"' in page and "<span" in page
    if n == 9:
        assert "mermaid-error" in page and "3回試行" in page
    if n == 14:
        assert "<svg" in page and "DIAGRAM" in page
    js = page.partition("<script>")[2]
    if n == 15:
        assert "lb-overlay" in js and "toc-" in js
    record({"htmlSHA256": hashlib.sha256(page.encode()).hexdigest(), "size": len(page),
            "embedded": page.count("data:image/png;base64,"), "svg": page.count("<svg"),
            "error": "3回試行" in page},
           ("CSSの実検査と適用後のHTMLを照合。対話・配置は未実施。" if design else
            "変換後のHTMLと各埋め込み要素を照合。起動や選択UIは未検査。図のHTTP応答は代替し外部送信なし。"))


def pdf(n, folder):
    from contextlib import redirect_stderr
    from io import StringIO
    from unittest.mock import patch
    from playwright.sync_api import Browser, Page
    program = scripts / "convert-pdf/convert_pdf.py"
    browser = os.environ.get("DOCUMENTS_CHROMIUM")
    if not browser and n != 15:
        return
    title = {7: "会議概要", 8: "設計書", 9: "月次報告", 10: "横長資料", 15: "非送信", 16: "送信許可"}[n]
    body = sample(title)
    if n in (8, 16, 15):
        body += "\n\n" + DIAGRAM
    if n == 8:
        body += "\n\n" + TABLE + "\n\n" + CODE
    src = put(folder / "資料.md", body)
    dest = folder / "資料.pdf"
    observation = {}
    original_run = subprocess.run
    original_context = Browser.new_context
    original_pdf = Page.pdf

    def capture_context(instance, *args, **kwargs):
        observation["offline"] = kwargs["offline"]
        observation["service_workers"] = kwargs["service_workers"]
        return original_context(instance, *args, **kwargs)

    def capture_print(instance, *args, **kwargs):
        observation["print"] = kwargs
        return original_pdf(instance, *args, **kwargs)

    def capture_html(command, *args, **kwargs):
        # Run only the installed HTML converter in this process so its HTTP client can
        # be isolated. The PDF converter and Chromium still handle the real HTML file.
        if not isinstance(command, list) or not command or command[0] != sys.executable:
            return original_run(command, *args, **kwargs)
        assert Path(command[1]) == scripts / "convert-html/convert.py"
        observation["htmlOffline"] = "--offline" in command
        if n == 15:
            observation["htmlArgs"] = command[4:]
            try:
                inline(*command[1:])
            except SystemExit as exc:
                observation["htmlExit"] = exc.code
                return subprocess.CompletedProcess(command, exc.code)
            raise AssertionError("HTML accepted an offline diagram")
        with patch("urllib.request.urlopen", return_value=svg_response()) as http:
            inline(*command[1:])
            observation["rendererRequests"] = http.call_count
            if http.called:
                assert http.call_args.args[0].full_url.startswith("https://mermaid.ink/")
        html_body = read(Path(command[3]))
        assert title in html_body
        if n in (8, 16):
            assert "DIAGRAM" in html_body
        if n == 8:
            assert "<table" in html_body and 'class="highlight"' in html_body
        return subprocess.CompletedProcess(command, 0)

    if n == 15:
        errors = StringIO()
        blocked = AssertionError("unexpected network or browser activity")
        with patch("subprocess.run", capture_html), redirect_stderr(errors), \
                patch("urllib.request.urlopen", side_effect=blocked) as http, \
                patch("socket.getaddrinfo", side_effect=blocked) as dns, \
                patch("socket.socket.connect", side_effect=blocked) as connect, \
                patch("playwright.sync_api.sync_playwright", side_effect=blocked) as launch:
            try:
                inline(program, src, dest)
            except SystemExit as exc:
                observation["exit"] = exc.code
        observation.update(rendererRequests=http.call_count, dns=dns.call_count, connections=connect.call_count,
                           browserStarts=launch.call_count, generated=dest.exists())
        assert observation["htmlOffline"] and observation["htmlExit"] == 2 and observation["exit"] == 1
        assert not any((http.called, dns.called, connect.called, launch.called, dest.exists())), observation
        assert "No diagram sent in offline mode" in errors.getvalue(), errors.getvalue()
        record(observation, "実HTML変換への引数と終了値を記録。通信・描画を遮断し、図の送信試行、ブラウザー起動、PDF生成がゼロ。図なしの設定はcase-07で検査。")
        return

    args = ["--chromium", browser]
    if n == 10:
        args.append("--landscape")
    if n in (8, 16):
        args.append("--allow-mermaid-upload")
    with patch.object(Browser, "new_context", capture_context), patch.object(Page, "pdf", capture_print), \
            patch("subprocess.run", capture_html):
        inline(program, src, dest, *args)
    assert observation["offline"] and observation["service_workers"] == "block"
    assert observation["htmlOffline"] == (n not in (8, 16))
    assert observation["rendererRequests"] == int(n in (8, 16))
    assert observation["print"]["print_background"] and set(observation["print"]["margin"].values()) == {"20mm"}
    binary = dest.read_bytes()
    assert binary.startswith(b"%PDF-")
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)", binary)
    width, height = map(float, box.groups())
    assert (width > height) == (n == 10) and 590 < min(width, height) < 600 and 838 < max(width, height) < 848
    observation["pagePt"] = [round(width), round(height)]
    record(observation, "実HTMLとオフラインChromiumでPDFを生成し、用紙寸法・余白・背景・通信設定を検査。図は代替SVG応答のみ。自然文の受付は未検査。")


def smartart(n, folder):
    from lxml import etree
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    drawing = "http://schemas.openxmlformats.org/drawingml/2006/"
    diagram = drawing + "diagram"
    rels = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    frame = slide.shapes.add_table(1, 1, 0, 0, 3000000, 2000000)
    graphic = frame.element.xpath(".//a:graphicData")[0]
    graphic.clear()
    graphic.set("uri", diagram)
    if n == 6:
        data = etree.Element("{" + diagram + "}dataModel")
        points = etree.SubElement(data, "{" + diagram + "}ptLst")
        for index, label in enumerate(["本部長", "営業部長", "技術部長", "営業1課"]):
            point = etree.SubElement(points, "{" + diagram + "}pt", modelId=str(index))
            etree.SubElement(point, "{" + drawing + "main}t").text = label
        edges = etree.SubElement(data, "{" + diagram + "}cxnLst")
        for a, b in ((0, 1), (0, 2), (1, 3)):
            etree.SubElement(edges, "{" + diagram + "}cxn", srcId=str(a), destId=str(b), type="parOf")
        part = Part(PackURI("/ppt/diagrams/data1.xml"),
                    "application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml",
                    slide.part.package, etree.tostring(data))
        rid = slide.part.relate_to(part, rels + "/diagramData")
        etree.SubElement(graphic, "{" + diagram + "}relIds", {"{" + rels + "}dm": rid})
    elif n == 20:
        etree.SubElement(graphic, "{" + drawing + "main}t").text = "営業"
    source = folder / "diagram.pptx"
    deck.save(source)
    target = folder / "diagram.md"
    run(scripts / "convert-from-pptx/convert_from_pptx.py", source, target)
    output = read(target)
    if n == 6:
        diagrams = re.findall(FENCE + r"mermaid\n(.*?)\n" + FENCE, output, re.DOTALL)
        assert len(diagrams) == 1, output
        lines = [line.strip() for line in diagrams[0].splitlines()]
        assert lines[0] == "flowchart TD"
        assert sorted(lines[1:]) == sorted([
            'S0["本部長"]', 'S1["営業部長"]', 'S2["技術部長"]', 'S3["営業1課"]',
            "S0 --> S1", "S0 --> S2", "S1 --> S3",
        ]), diagrams
    elif n == 20:
        assert "- 営業" in output and "mermaid" not in output, output
    else:
        assert "解析失敗・テキスト抽出不可" in output, output
    record({"markdown": output}, "実PPTXに図形フレームと必要なデータ部品を構成して変換。階層の各辺または欠落時の代替文を照合。", "workflow")


def embedded_formats(folder):
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    image = folder / "picture.png"
    Image.new("RGB", (40, 20), "blue").save(image)
    slide.shapes.add_picture(str(image), 0, 0)
    # Only inert bytes, no executable content or active SVG.
    samples = [("svg", "image/svg+xml", b'<svg xmlns="http://www.w3.org/2000/svg"/>'),
               ("exe", "application/octet-stream", b"not an image")]
    for i, (ext, mime, blob) in enumerate(samples, 2):
        shape = slide.shapes.add_picture(str(image), 0, i * 500000)
        part = Part(PackURI(f"/ppt/media/sample{i}.{ext}"), mime, slide.part.package, blob)
        rid = slide.part.relate_to(part, RT.IMAGE)
        shape.element.xpath(".//a:blip")[0].set(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed", rid)
    src, dest = folder / "input.pptx", folder / "output.md"
    deck.save(src)
    result = run(scripts / "convert-from-pptx/convert_from_pptx.py", src, dest)
    assets = folder / "output_images"
    output = sorted(p.name for p in assets.iterdir())
    assert output == ["slide1_img1.png", "slide1_img2.bin", "slide1_img3.bin"], output
    references = sorted(re.findall(r"^!\[[^]\r\n]*\]\(([^)\r\n]+)\)\s*$", read(dest), re.MULTILINE))
    assert references == ["output_images/" + name for name in output], references
    assert all((dest.parent / ref).is_file() for ref in references)
    assert result.stderr.count("normalized to 'bin'") == 2, result.stderr
    assert (assets / output[0]).read_bytes() == image.read_bytes()
    assert [(assets / name).read_bytes() for name in output[1:]] == [s[2] for s in samples]
    record({"images": references, "warnings": result.stderr.count("normalized to 'bin'")},
           "実PPTXにPNGと無害なSVG・分類外の静的データを埋め込み、出力名・実バイト・MD参照と警告2件を照合。", "workflow")


def limits(n, folder):
    import zipfile
    program = scripts / "convert-from-pptx/convert_from_pptx.py"
    source = folder / "input.pptx"
    target = folder / "output.md"
    if n in (21, 74):
        # Exercise the installed API with smaller budgets instead of generating
        # hundreds of MiB per host. File parsing and writes use the real implementation.
        from contextlib import redirect_stderr
        from io import StringIO
        import runpy
        from unittest.mock import patch
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        if n == 74:
            icon = folder / "icon.png"
            Image.new("RGB", (32, 32), "yellow").save(icon)
            for i in range(100):
                slide.shapes.add_picture(str(icon), i * 1000, 500000)
            key, budget = "MAX_TOTAL_IMAGE_BYTES", 85 * icon.stat().st_size
            reason = "total image bytes would exceed MAX_TOTAL_IMAGE_BYTES"
        else:
            key, budget = "MAX_TOTAL_UNCOMPRESSED_BYTES", 32768
            reason = "Input PPTX exceeds uncompressed size limit"
        deck.save(source)
        main = runpy.run_path(str(program))["main"]
        baseline = main.__globals__[key]
        assert baseline == 256 * 1024 * 1024
        errors = StringIO()
        with patch.dict(main.__globals__, {key: budget}), redirect_stderr(errors):
            code = main([str(source), str(target)])
        count = len(list((folder / "output_images").glob("*.png")))
        assert code == 1 and not target.exists() and reason in errors.getvalue(), errors.getvalue()
        assert count == (85 if n == 74 else 0), count
        record({"exit": code, "limit": key, "images": count, "configuredBytes": baseline},
               "実PPTXと導入済みAPIで上限超過を検証。試験時のバイト上限だけを縮小し、実際の256MiB書込は未実施。")
    elif n == 55:
        # A bounded, highly compressible 32 KiB test member, never a large expansion.
        with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("sample.txt", b"x" * 32768)
        result = run(program, source, target, code=1)
        assert "Suspicious compression ratio" in result.stderr and not target.exists()
        record({"exit": result.returncode, "rejected": "Suspicious compression ratio" in result.stderr},
               "32 KiBの試料で圧縮率検査を実行し、変換前に拒否・未出力を確認。", "workflow")
    elif n == 60:
        deck = Presentation()
        deck.slides.add_slide(deck.slide_layouts[6])
        deck.save(source)
        original = put(folder / "original.md", "keep")
        try:
            target.symlink_to(original)
        except OSError:
            return
        result = run(program, source, target, "--force", code=1)
        assert "Refusing to write through symlink" in result.stderr and read(original) == "keep"
        record({"exit": result.returncode, "original": read(original)}, "試験用リンク経由の上書きを実際の強制指定でも拒否。", "workflow")
    elif n == 63:
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.turbo_add_enabled = True
        icon = folder / "pic.png"
        Image.new("RGB", (10, 10), "green").save(icon)
        for i in range(1001):
            slide.shapes.add_picture(str(icon), i, i)
        deck.save(source)
        result = run(program, source, target, code=1)
        count = len(list((folder / "output_images").glob("*.png")))
        assert "MAX_IMAGE_COUNT_PER_PPTX" in result.stderr and count == 1000 and not target.exists(), result.stderr
        record({"exit": result.returncode, "images": count}, "実画像を1001回配置したPPTXで1000枚を書き出し、1001枚目の保存前に制限で停止。", "workflow")


project = root / "project"
subprocess.run(["git", "init", "-q", str(project)], check=True, timeout=10)
put(project / ".gitignore", ".agent/.local/\n")
session = project / ".agent/.local/work/20260527_02_documents"
session.mkdir(parents=True)
# Keep Python's intermediate HTML under its Git root. Chromium uses the runner's shorter
# isolated TEMP path so its nested GPU/Network cache filenames fit on Windows.
tempfile.tempdir = str(session)

def exercise(index, case):
    kind = case["skill"].split(":")[1]
    number = int(Path(case["file"]).name.split("_")[0].split("-")[1])
    directory = (session if kind.startswith("doc-") else root) / f"c{index}"
    directory.mkdir()
    if kind == "transcript-converter":
        transcript(number, directory)
    elif kind in ("md-renderer", "docx-renderer"):
        renderer(number, directory, kind.split("-")[0])
    elif kind == "local-minutes":
        local(number, directory)
    elif "/meeting-minutes/evals/" in case["file"] and number in (2, 4):
        transcript(number, directory, command=True)
    elif kind == "doc-convert-from-pptx" and number in (26, 43, 45, 51, 52, 53, 54):
        extract(number, directory)
    elif kind == "doc-convert-pptx" and number in (3, 9, 10, 11, 12, 13, 15, 16, 17, 18, 20, 25):
        pptx(number, directory, False)
    elif kind == "doc-add-design-pptx" and number in (1, 2, 7, 11):
        pptx(number, directory, True)
    elif kind == "doc-convert-html" and number in (1, 2, 3, 9, 12, 13, 14, 15):
        html(number, directory, False)
    elif kind == "doc-add-design-html" and number in (1, 2, 8, 12):
        html(number, directory, True)
    elif kind == "doc-convert-pdf":
        pdf(number, directory)
    elif kind == "doc-convert-from-pptx" and number in (6, 20, 65):
        smartart(number, directory)
    elif kind == "doc-convert-from-pptx" and number == 22:
        embedded_formats(directory)
    elif kind == "doc-convert-from-pptx" and number in (21, 55, 60, 63, 74):
        limits(number, directory)

failures = []
for index, case in enumerate(config["cases"]):
    try:
        exercise(index, case)
    except (Exception, SystemExit):
        failures.append(case["file"] + "\n" + traceback.format_exc())
if failures:
    raise AssertionError("\n".join(failures))
put(root / "observations.json", json.dumps(rows, ensure_ascii=False))
