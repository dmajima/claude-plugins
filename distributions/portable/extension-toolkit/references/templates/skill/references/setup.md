# Python の環境

{skill-name} のスクリプトが使う環境の作り方。Claude Code だけで使う単独のスキルのためのもので、プラグインに入れるスキルでは使わない。プラグインでは、環境をプラグインに 1 組だけ置く。

- 依存は、スキルの `scripts/requirements.txt` に、版を決めて書く。
- 環境は、今回の作業先に作る。スキルのディレクトリや、利用者のホームの直下には作らない。
- 既に環境があれば、作り直さずに使う。

`<スキル>` は SKILL.md のあるディレクトリ、`<作業先>` は今回の作業のファイルを置くディレクトリ。どちらも、実行のときに絶対パスに置き換える。

```sh
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
python -m venv "<作業先>/.venv"
"<作業先>/.venv/Scripts/python.exe" -m pip install -r "<スキル>/scripts/requirements.txt"
```

Linux では `Scripts/python.exe` を `bin/python` と読み替える。以後のスクリプトも、この環境の Python を絶対パスで指定して動かす。
依存を満たせなければ止まり、足りないものを伝える。作業が終わったら、この作業で作った環境だけを消す。
