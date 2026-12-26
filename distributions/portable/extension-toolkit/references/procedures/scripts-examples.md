# スクリプトの良い例と悪い例

決まりは [scripts-policy.md](../policies/scripts-policy.md)。ここには、判断に迷いやすい形だけを載せる。

## 1. 処理の直書き

悪い例。条件と例外の処理を、資料の中に書いている。直すたびに、写した先も直すことになる。

```python
import yaml, json
with open(skill_md, encoding="utf-8") as f:
    parts = f.read().split("---", 2)
if len(parts) < 3:
    raise SystemExit("frontmatter が無い")
print(json.dumps(yaml.safe_load(parts[1]), ensure_ascii=False))
```

良い例。処理は `scripts/checks/` のファイルに置き、本文には呼び出し方だけを書く。

```sh
"$PYTHON" "$SKILL_DIR/scripts/checks/run_checks.py" --target "$TARGET" --output "$RESULT"
```

## 2. 1 つの仕事の命令

良い例。1 行で、1 つの仕事だけをする。ファイルに分けなくてよい。

```sh
git -C "$ROOT" status --short
```

## 3. Python の環境

悪い例。環境の作り方を、Skill ごとに書いている。

```sh
python -m venv "$WORKSPACE/.venv"
"$WORKSPACE/.venv/Scripts/pip" install -r requirements.txt
```

良い例。プラグインに 1 組だけあるスクリプトを呼ぶ。作業フォルダの確かめ、印、依存のハッシュの照合は、その中で行う。

```sh
bash "$PLUGIN_DIR/scripts/setup/setup_venv.sh" -WorkDir "$TASK_DIR/workspace"
```

## 4. 同梱ファイルの探し方

悪い例。ホストの変数か、作業ディレクトリに頼っている。ほかのホストや、違う場所から呼ぶと動かない。

```js
const template = readFileSync('./references/templates/report.md', 'utf8')
```

良い例。スクリプト自身の位置から求める。

```js
const template = readFileSync(new URL('../../references/templates/report.md', import.meta.url), 'utf8')
```

## 5. 既存のプラグインを合わせるとき

旧構成のプラグインを新構成へ移す作業は、[restructure-toolkit](../../skills/restructure-toolkit/SKILL.md) の手順で行う。置き場の移動とリンクの書き換えは生成器が行い、直書きの切り出しと、環境のスクリプトの統合は人が行う。
