# 試験の、有効な形の .git の目印（LD-97 の (2)・LD-99 の (4)）
# git_ro と paths.find_repo_root は、git の探索の順で、厳しい形の git のフォルダ（HEAD がリンクでないファイルで「ref: refs/」＋名前＋LF
# だけか小文字の 16 進の oid＋LF だけ・objects と refs がリンクでないフォルダ）を見つけたときだけリポジトリとみなす（core/gitshape）。
# 偽の git の実行器に答えさせる試験は、空の .git ではなくこの目印を置く。config は置かない（git_ro が設定を本物の git に解かせる
# 段〔LD-99 の (1)〕を通らないので、偽の git の試験は本物の git を起動しない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os


def make(root):
    """root（作業ツリーの根）に有効な形の .git を作り、その場所を返す（あれば足りないものだけ足す）"""
    dot_git = os.path.join(root, ".git")
    for folder in ("objects", "refs"):
        os.makedirs(os.path.join(dot_git, folder), exist_ok=True)
    head = os.path.join(dot_git, "HEAD")
    if not os.path.exists(head):
        with open(head, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("ref: refs/heads/main\n")
    return dot_git
