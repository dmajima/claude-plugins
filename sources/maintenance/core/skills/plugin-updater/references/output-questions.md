# Claude Code の更新失敗時の質問文

[結果報告の書式と変数の定義](output-formats.md)

## Phase G-1 質問文（疑似コード）

### 変数定義（SSOT）

質問文で使用する変数:

| 変数 | 定義 | 集計タイミング | 出典 |
|------|------|--------------|------|
| `<N>` | 失敗総数（Failed のみ。Missing / Unknown / **Skipped 全区分** は含まない） | Phase F-1 集計時点 | ADR-PU-007 / ADR-PU-009 |
| `<M>` | Phase B-1 で Failed と判定されたマーケットプレイスの件数 | Phase B-1 完了時点 | ADR-PU-007 |
| `<P>` | Phase C/D/E で Failed と判定されたプラグインの件数 | Phase C/D/E 完了時点 | ADR-PU-007 |
| `<bn>` | **サーキットブレーカー作動 MP 件数**（同一 MP 累計 3 件以上 Failed で作動済みの MP の数。`<M>` とは別カウント。`<M>` は B-1 単独の Failed、`<bn>` は B-1/C/D/E 横断累計が閾値到達したもの） | Phase F-1 集計時点で確定（Phase G-1 直前まで保持） | ADR-PU-006 |

> **Skipped 区分のリトライ対象外性（再掲）**: Phase A-3 由来 5 区分（現在のプロジェクト外 /
> 未インストール / disabled / enabledPlugins 未登録 / projectPath 欠落）および A-2 / B-1 / XR-1 由来の
> 各 Skipped 区分はいずれも `<N>` / `<M>` / `<P>` のカウントに含まれず、Phase G-1 / G-2 の選択肢にも
> 現れない。これらは「設定変更でしか解消しない永続的状態」であり CLI リトライで回復しないため
> （ADR-PU-007 の Missing と同等の扱い）。Phase F-4 の「次のアクション」でユーザに設定変更を促す。

`<N> = <M> + <P>`。`<bn>` は `<M>` の部分集合ではなく、**B-1 / C/D/E すべての Failed を MP 単位で
横断集計した結果として 3 件以上に達した MP の件数**であり、独立した変数。

### `<warn_breaker>` 発火条件と文言（SSOT）

| 項目 | 定義 |
|------|------|
| **発火条件** | `<M> >= 1`（MP 単位 Failed が 1 件以上） |
| **発火文言** | マーケットプレイスの失敗は `<M>` 件です。一括再実行は全件が失敗し、すべて再試行可能な場合に限ります。 |
| **UI 制御** | 遮断中の対象と、一括再実行で対象が広がるマーケットプレイスは選択肢に含めない。再試行可能な対象がなければ結果だけを報告する。 |

```text
# pseudocode: Claude が AskUserQuestion ツールを呼び出すパターン
# N > 5 の場合は options から「個別に判断」を除外する（連続質問による UX 劣化防止）
AskUserQuestion({
  questions: [{
    question: "<N> 件の更新失敗があります（マーケットプレイス: <M> 件 Failed / プラグイン: <P> 件 Failed）。どう対応しますか？",
    header: "更新失敗対応",
    options: [
      { label: "全件リトライ", description: "再試行可能な失敗分だけをもう一度更新する。<warn_breaker>" },
      // <warn_breaker> の発火条件・文言・UI 制御は本ファイル「`<warn_breaker>` 発火条件と文言（SSOT）」表を参照
      // N <= 5 のときのみ次の選択肢を含める
      { label: "個別に判断", description: "Failed エントリごとにリトライ / スキップを選択" },
      { label: "全件スキップ", description: "Failed エントリは諦めて完了する" }
    ],
    multiSelect: false
  }]
})
```

---

## Phase G-2 質問文（疑似コード）

質問テキストの `<error>` は XR-3 サニタイズ後の値。500 字を超える場合は「...（省略）」で切り詰める
（マスクトークン `***...***` の途中で切らない）。

> **識別子文脈の扱い**: 質問文中の `<plugin>@<marketplace>` は **プラグイン識別子内文脈**
> （output-sanitization.md XR-3「文脈内」判定）として扱い、デフォルトマスクの対象外とする。
> XR-1 で各部 64 字以下に制限済みのため、識別子全体が 40 字超でも誤マスクされない。
> 規則ベースの GitHub PAT 等のパターンが識別子に偶然合致する場合のみマスクされるが、
> プラグイン名命名規則（XR-1）と PAT パターンは構造的に重複しない。

### 切り詰めアルゴリズム（疑似コード）

```text
function truncate_with_mask_safety(text, limit=500):
    if len(text) <= limit:
        return text

    cut = text[:limit]

    # 1. 末尾から走査して、未閉鎖の `***` ペア境界に到達するまで後退
    # `***...***` パターンは固定マーカーで両端が `***` のため、
    # cut 内の `***` 出現回数が **奇数** であれば最後の `***` ブロックが未完結
    # count_occurrences は **重複なしの非貪欲マッチ数**（Python の `re.findall(r'\*\*\*', cut)` と同等）
    star_count = count_occurrences_nonoverlapping(cut, "***")
    if star_count % 2 == 1:
        # 最後の `***` 出現位置の手前まで切り戻す
        last_star_pos = rfind(cut, "***")
        cut = cut[:last_star_pos]

    # 2. 山括弧マスク `<...>` の途中切断回避（UX 改善・ホワイトリスト方式必須）
    # CLI 自由形式テキスト中の `<n>` `<branch>` 等を誤切り戻ししないよう、
    # **既知マスク文言のみ** をホワイトリスト判定する
    # 各エントリは XR-3 規則本体テーブルの「置換後」列に出現する固定マスク文言。
    # `<scheme>` は単独ではなく `<scheme>://***@` 形式で出力されるが、登録対象は
    # **`<scheme>` 部分の前方一致切り戻しのみ**（例: 切断が `<sc` `<sch` `<schem` で起きた場合に
    # 前方一致で `<` の手前まで戻す）。`://***@` 部分の切断（例: `<scheme>://`）は機密性を
    # 持たない（`***` 自体がマスク済み文言で `@` も区切り記号のみ）ため対象外。これは意図的な
    # 設計選択。
    KNOWN_ANGLE_MASKS = ["<netrc-credential>", "<scheme>", "<ssh-key-path>", "<user-home>"]
    for mask in KNOWN_ANGLE_MASKS:
        # cut の末尾が mask の前方一致部分文字列（例: "<netrc-cred"）であれば切り戻す
        for i in range(1, len(mask)):
            prefix = mask[:i]
            if cut.endswith(prefix):
                cut = cut[:-i]
                break
        else:
            continue
        break

    return cut + "...（省略）"
```

**設計意図**:
- 既知マスクトークン（`***GITHUB_TOKEN***` / `***POSSIBLE_SECRET***` 等）は両端が `***` で固定。
  `***` の出現回数が偶数なら全ペアが完結している。奇数なら最後の `***` ブロックが切れているため、
  その手前まで戻すことで「機密が部分露出する事故」を回避する。
- `count_occurrences_nonoverlapping` は **重複なしの非貪欲マッチ**（`***A******B***` のような
  連続出現は 4 回として正しくカウント）。Python では `len(re.findall(r'\*\*\*', text))` 相当。
- 山括弧マスク（`<netrc-credential>` / `<scheme>://***@` / `<ssh-key-path>` / `<user-home>` 等）は
  部分露出しても秘匿性を破らないが、UX 改善のため山括弧途中切断も回避する。
- **将来マスク文言を変更する際の注意**: 本アルゴリズムは「マスクトークン両端が `***` 3 連で固定」
  「山括弧マスクは `<...>` 1 ペアで完結」を前提とする。`****` 4 連や `<<...>>` 2 重山括弧などの
  新フォーマットを追加する場合、本切り詰めロジックの偶奇判定 / 山括弧マッチングを更新する必要が
  ある。
- **山括弧マッチングのホワイトリスト化（v1.0.0 で必須）**: CLI 出力の自由形式テキストに `<` `>` が
  混入する場合（例: `Failed: parse error at line <30>`）、未限定の `last_lt_pos > last_gt_pos` 判定は
  誤動作する。上記疑似コードの **`KNOWN_ANGLE_MASKS` ホワイトリスト方式が SSOT**。
- **同期義務（XR-3 と `KNOWN_ANGLE_MASKS`）**: output-sanitization.md XR-3 規則本体テーブルに
  山括弧マスク文言（`<...>` の置換後）を追加する際は、**同一コミットで** 本ファイルの
  `KNOWN_ANGLE_MASKS` リストにも追記する。ADR-PU-004 SSOT 配置原則の運用拡張として、XR-3
  追加変更時のチェックリストに本同期作業を含める。
- **登録判定基準**:
  - **登録すべき**（XR-3 マスクトークン）: `<netrc-credential>` / `<scheme>` / `<ssh-key-path>` /
    `<user-home>` 等の **XR-3 規則本体テーブルの「置換後」列に固定文言として出現するもの**。これらは
    実行時に値が変わらない静的マスク文言。
  - **登録してはならない**（テンプレート変数）: `<plugin>` / `<scope>` / `<error>` / `<count>` /
    `<name>` / `<value>` / `<M>` / `<P>` / `<N>` / `<bn>` 等の **実行時に実値（プラグイン名等）に
    置換されるプレースホルダ**。`KNOWN_ANGLE_MASKS` に登録すると実値が誤マスクされる事故が発生する。
  - 判定が曖昧な場合は本ファイル冒頭の「`<...>` 表記の 2 種類区別」セクションを参照。

```text
# pseudocode: Claude が AskUserQuestion ツールを呼び出すパターン
AskUserQuestion({
  questions: [{
    question: "[<scope>] <plugin>@<marketplace> の更新に失敗しました（理由: <サニタイズ後のerror>）。リトライしますか？",
    header: "個別失敗対応",
    options: [
      { label: "リトライ", description: "もう一度更新を試行" },
      { label: "スキップ", description: "このエントリは諦める" }
    ],
    multiSelect: false
  }]
})
```
