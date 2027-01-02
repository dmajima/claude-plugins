"""Windows の対話の画面を、ConPTY を通して読む。session.mjs から呼ぶ。

引数は要求の JSON（command・env・cwd・wait・seconds・linger）。画面の文字を標準出力に書く。
pywinpty と pyte が要る。どちらも試験だけに使い、配布物には含めない。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import threading
import time

import pyte
from winpty import PtyProcess


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as file:
        request = json.load(file)
    # 流れて消えた行も読めるように、縦に長い画面にする。
    screen = pyte.Screen(150, 60)
    stream = pyte.Stream(screen)
    process = PtyProcess.spawn(request["command"], cwd=request["cwd"], env=request["env"], dimensions=(60, 150))
    chunks = []

    def pump() -> None:
        while True:
            try:
                chunks.append(process.read(65536))
            except (EOFError, OSError):
                return

    threading.Thread(target=pump, daemon=True).start()

    def look() -> str:
        time.sleep(0.5)
        while chunks:
            stream.feed(chunks.pop(0))
        return "\n".join(line.rstrip() for line in screen.display if line.strip())

    text = ""
    deadline = time.monotonic() + request["seconds"]
    while time.monotonic() < deadline and process.isalive():
        text = look()
        if request["wait"] in text:
            # 待った文字の後に出るものも読む。
            deadline = time.monotonic() + request["linger"]
            while time.monotonic() < deadline and process.isalive():
                text = look()
            break
        # Codex の、新しいモデルの案内。今のモデルを選ぶ。混んだ端末ではキーが届かないことがあるので、画面を見ながら押す。
        if "Use existing model" in text:
            process.write("\r" if "› 2. Use existing model" in text else "\x1b[B")
    try:
        process.terminate(force=True)
    except PermissionError:  # 1 度目の停止で終わりかけているものを、もう一度止めようとすると、Windows が断る。
        ended = time.monotonic() + 10
        while process.isalive():
            if time.monotonic() > ended:
                raise
            time.sleep(0.1)
    print(text)


main()
