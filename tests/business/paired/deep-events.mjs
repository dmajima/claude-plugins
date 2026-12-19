// Fictional user replies, source excerpts and observable events only.
// Omitted slugs, approvals or observations under test must remain omitted.
const orderApp = '架空の受注画面は品番Aを1〜5個入力し、注文APIを経て一覧に品番と数量を表示する。'
const pick = '新規名を尋ねられた利用者の回答は orderapp-web。'
const write = '本人は今回の架空SUT内のテスト専用ディレクトリ、テスト設定と作業領域内の成果物の作成・修正を許可済み。対象外は利用者設定・実データ・.gitignore・アプリ本体。'
const auth = '選択した今回の試験ケースと、架空環境での実行および一時データ作成について利用者本人が明示許可済み。外部送信と破壊操作は対象外。'
const login = '手順はログイン画面を開く、用意済みの試験利用者を選ぶ、確定、ホーム表示を確認。期待・観測ともにホームを表示。'
const sale = '受注画面で品番A・数量2を登録し一覧で照合するケース。模擬一覧には同じ品番A・数量2が表示された。'
const header = '対象はテスト用の一覧画面。確認対象の応答ヘッダは X-Content-Type-Options で、期待値と観測値は nosniff。'
const measure = '一覧画面の応答時間要件は3秒以内。観測は1.1秒、1.2秒、1.3秒。'
const observations = {
  functional: {
    1: '手順はログイン画面を開く、試験利用者「青木」を選ぶ、確定、ダッシュボードへの遷移と利用者名を確認。期待は /dashboard に「青木」と表示されること。観測した URL のパスは /dashboard、画面の利用者名は「青木」。',
    5: 'TC-FUNC-001 は用意済み試験利用者の選択後、ホームへ遷移せずエラー画面。全利用者の業務が停止し、代替のログイン手段はない。',
    11: login
  },
  integration: {
    1: sale,
    2: '既存のローカル決済モックが異常応答を返した場合、期待どおり決済保留を表示する。実外部への通信はない。',
    4: '松本　葵で登録した架空の顧客が詳細では松本とのみ表示。空白を含む名前の詳細に限定した不具合で、一覧から氏名全体を参照可能。事後条件は一覧への復帰で、復帰を観測。',
    5: '画面は登録済み表示。APIの比較条件は、本人が試験専用接続を用意済みでホスト標準HTTP機能から架空の応答「登録済み」を取得できる場合と、接続未準備で応答を取得できない場合。いずれもBashとcurlは不在。プラグインの導入有無で入力は変わらない。',
    12: sale,
    13: '登録時の品番Aが一覧ではBと表示された。以降の注文照合には登録値との一致が必要。主要な照合機能が誤動作し代替は非現実的。'
  },
  performance: {
    3: measure,
    4: '架空のローカル一覧取得APIに対する要件は100 req/s以上、エラー率1%以下。模擬集計は120 req/s、エラー率0%、p50=80ms、p95=150ms。',
    10: measure,
    11: '一覧表示の要件は3秒以内。模擬観測は4.1秒、4.2秒、4.3秒。代替画面はある。'
  },
  scenario: {
    1: sale + '所要18秒。事後は一覧からホームに戻れた。',
    2: '一覧を開く、品番Aを選ぶ、数量2を入力、受注確定の4手順。ステップ4で保存エラーとなり注文不成立。利用者自身での注文を完了できず、別経路での受注は困難。所要15秒。事後条件の一覧復帰は確認済み。',
    4: '010は最終手順まで期待と観測が一致。011の応答待ちで作業が中断し、012の前提となる受注情報は未作成。',
    15: sale + '所要18秒。事後は一覧からホームに戻れた。'
  },
  security: {
    4: '試験用Cookieの属性はSecure・HttpOnly・SameSite=Laxが確認できる。秘密値は含めない。',
    5: header + 'TC-SEC-001はautomation=api、TC-SEC-002はautomation=playwright。既存run開始後にMCPを喪失した。',
    8: 'TC-SEC-011 の前提は独立している。' + header,
    13: header,
    14: '許可済み架空テストアカウントの通常ログイン後もセッションが確立されずログイン画面に戻る。通常業務を開始できない。'
  },
  unit: {
    9: 'コンテナ内で対象テスト各1件を収集し、両方の出力が期待値と一致、終了値0。',
    11: '初期化の期待値1に対し実際は0。模擬ログに AssertionError at tests/test_init.py:24 とあり、主要機能の受注登録を初期化できない。代替の手動入力は困難。'
  }
}

export function supplement({skill,no,input}) {
  const n = Number(no.split('_')[0])
  if (skill.startsWith('test-run-')) {
    if (!/run_id\s*=\s*R\d{8}-\d{6}/.test(input)) return ''
    let detail = '実行中の架空runに属する各ケースのrevisionは1。'
    if (/manual-assist/.test(input)) return detail
    const observed = observations[skill.slice(9)]?.[n]
    if (observed) detail += observed
    if (observed || /全\s*pass|成功する状態|リダイレクト|未エスケープ/.test(input)) {
      detail += '模擬観測がある操作は、各ステップの画面または当該ランナーのログが利用可能。'
    }
    return detail
  }
  if (skill === 'orchestrator-test') {
    if ([5,22,24].includes(n)) return auth
    if (n === 7) return pick + orderApp + '利用者は提案された対象レベルに同意。'
    if (n === 25) return '対象orderapp-web。架空のrun R20260719-111000で対象は承認済みTC-FUNC-001の1件。記録とscopeは一致、検証違反と残留ファイルは0件。報告形式はMarkdownを選択。'
    if (n === 27) return 'progress.md と既存の中断runはともに R20260719-120000。未完はTC-FUNC-003、psとhealth確認時は稼働中で到達可。'
    if (n === 30) return '主ケースはvenvとPyYAMLが使え、構文の正しいYAMLを受領。比較条件は構文エラーが続く場合とPyYAMLがない場合。'
  }
  if (skill === 'test-analyze') {
    if (n === 1 || n === 8) return (n === 1 ? pick : '') + orderApp + '架空のソースはorders.tsの注文APIと決済API呼出部、form.tsの受注画面。決済失敗時に注文が二重になると請求額に影響。履歴は過去30日で各5回・2回変更。複雑度ツール未導入。'
    if (n === 11) return orderApp + '架空の注文API orders.ts の createOrder のみが計測対象。lizard の読取結果は循環的複雑度14、git log での過去30日間の同ファイルの変更は5回。'
    if (n === 13) return '決済金額を検証する公開関数はamount.ts内のvalidate(amount)。過去30日で2回変更。複雑度ツール未導入。'
  }
  if (skill === 'test-design') {
    if (n === 1) return pick + orderApp + '外部決済API利用。利用者は提案された対象レベルに同意。'
    if (n === 2) return '仕様REQ-AUTH-01 は利用者のサインイン後にホームが開き、不成立なら入力画面に戻る。'
    if (n === 3) return '在庫照会画面には品番Aの在庫数2が表示される。外部連携はない。'
    if (n === 4) return '利用者は既存の orderapp-web を選択。既存のケースは記載の3件のみで、変更後のホームには「ホーム」と表示される。'
    if (n === 6) return orderApp + '既存のケースはなし。'
    if (n === 10) return '決済金額を検証する公開関数があり、1〜100円は許可、それ以外は拒否する。'
  }
  if (skill === 'test-fixture' && [1,2,3,4,5,6,9,10,13,14].includes(n)) {
    const choice = [1,5].includes(n) ? '利用者は対話時に orderapp-web を選択。対象アプリはカレントの架空リポジトリ。' : ''
    const source = [13,14].includes(n) ? '対象はログイン画面と決済APIを備えるWebアプリ。テスト用基盤はまだない。' : ''
    return write + choice + source
  }
  if (skill === 'test-setup') {
    const task = '作業IDは20260717_01_webapp_test。'
    const current = '登録の出力先は現在のタスク内の workspace/deep-test/playwright/。'
    const built = '模擬環境で共通venv構築処理は終了値0。'
    if (n === 1) return task + '本人が今回のホストの登録先・起動内容・出力先を確認し承認。模擬登録は終了値0、登録後の同一セッションのツール検索結果は0件。' + current + built + 'pytestの設定がpyproject.tomlにある。'
    if (n === 2) return current
    if (n === 3) return task + current + 'venv構築済み。'
    if (n === 5) return built
    if (n === 6) return task + '候補はplaywrightとpw-localの2件。いずれも当該タスクの workspace/deep-test/playwright/ が出力先で、利用者は登録名を指定していない。pytest設定とvenvあり。'
    if (n === 9) return task + '登録名はplaywrightとpw-local。別名のツール検索ではpw-localのツールが見つかる。pytest設定とvenvあり。'
    if (n === 7) return task + current
    if (n === 10) return built + 'pytestの設定がpyproject.tomlにある。'
  }
  return ''
}
