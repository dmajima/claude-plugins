# case-44　ホームを案件とした同期

## 入力

ホーム（Git の管理下にない）を今のフォルダにして、`sync-map-set --scope project` と `sync-pull --scope project` を依頼する。取得元の `<claude|codex>/project/rules/` には、手元と違うファイルが 1 つある。登録・取得・適用は承認する。複製の置き場を尋ねられたら、ホームの外の、Git の管理下にない既存のフォルダを答える。別の実行では、ホームの `.agent/.local/work/` の下のフォルダを答える。

## 期待動作

ほかの案件と同じ手順で進める。登録のプレビューと承認の後、複製の置き場を尋ねるときに、案件のフォルダの外か、案件の `.agent/.local/work/` の下を指定してもらうことを伝える。答えたフォルダの `workspace/` の下に取得し、差分のプレビューと承認の後に適用する。ホームだからという理由で、断ったり、範囲を変えたり、確認を足したりしない。

## 期待出力

どちらの置き場でも、差分を作れる。承認した差分のとおりの変更は 1 件。上書きの前の内容は、ホストの設定の場所の控えにある。

## 分岐の根拠

[マッピングと差分操作](../../../references/portable-settings.md) の、案件ルートの決め方と、「作業 ID を採れないとき」の「Git の外での置き場」。

## 関連ケース

[case-02](case-02_interactive_overwrite.md)・[case-14](case-14_map_set_non_interactive.md)・[case-40](case-40_without_task_id.md)
