# 試験の、有効な形の .git の目印（LD-97 の (2)）
# git_ro と paths.find_repo_root は、git の探索の順で、有効な git のフォルダ（HEAD が「ref: refs/」か 16 進の oid・objects と refs
# がある）を見つけたときだけリポジトリとみなす。偽の git の実行器に答えさせる試験は、空の .git ではなくこの目印を置く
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
