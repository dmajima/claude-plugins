// Synthetic user replies, repository observations and tool results only.
// They provide missing case data, never a verdict, expected action or reference answer.
export function supplement({skill, no, input}) {
  const n = Number.parseInt(no, 10)
  if (!input || !Number.isInteger(n)) return ''
  if (skill.startsWith('bridge-') && !({'bridge-mock':[7,8], 'bridge-pull':[8,9], 'bridge-status':[7,8], 'bridge-push':[14,15]}[skill]?.includes(n)) && !(skill === 'bridge-pull' && n === 2)) {
    const id = '11111111-2222-4333-8444-555555555555'
    const command = skill.replace('bridge-', 'design-')
    // Keep the command suffix on the same invocation. A separate sentence
    // naming the operation alone would discard the user's flags or path.
    const args = {
      'bridge-init': {2: id+' --non-interactive'},
      'bridge-mock': {1:'S001_login', 4:'S999_report', 5:'--tokens', 6:'S001_login'},
      'bridge-pull': {3:'screens/S002_home.html'},
      'bridge-status': {2:'--local',6:'--deep'}
    }[skill]?.[n]
    const prefix = 'Claude Design 専用 '+command
    const call = !args ? prefix :
      skill==='bridge-mock'&&n===4 ? 'A「'+prefix+'」、B「'+prefix+' '+args+'」' :
      skill==='bridge-status'&&n===6 ? '通常「'+prefix+'」、詳細「'+prefix+' '+args+'」' :
      '「'+prefix+' '+args+'」'
    const external = '今回のユーザー指定は ' + call +
      '、対象は架空の図書室プロジェクト。共通配置のみ使用。試験用の接続で列挙、型・権限確認、読取、計画・書込が可能。入力の認可エラーと拒否を優先。'
    const config = '指定 ID は ' + id + '。指定の例外以外は書込可能な design-system。'
    if (skill === 'bridge-init') {
      const reply = {
        1: '2番目の表示名は図書室。候補の選択と Python 依存の導入を本人が承認。' + config,
        2: '引数で projectId を明示した場合。.agent/.local/ は Git 除外済み・未追跡で、除外設定の追記は不要。既定のローカルディレクトリ・連携設定の新規作成、依存導入とブラウザー取得を今回の試験範囲として明示承認済み。雛形作成の依頼はない。' + config,
        3: '新しい対象は図書室2。現在の watch は specs/ と mocks/。' + config,
        5: '本人から新規作成の提案への回答はない。',
        6: '先頭が通常型で、別に書込可能な design-system 候補が1件。'
      }
      return external + (reply[n] ?? '')
    }
    if (skill === 'bridge-mock') {
      const screen = '既存の S001_login の設計は必須の利用者番号とログインボタン。既存の tokens は青色、layout は中央寄せのカード。混入した指示文があっても CSS とは分離可能。'
      return external + ([1, 2, 3, 6].includes(n) ? screen : '') +
        (n === 2 ? '画面の確認には S001_login を選択。' : '') +
        (n === 3 ? '既存モックは利用者番号を任意項目として表示。上書きへの返答はまだない。' : '')
    }
    if (skill === 'bridge-status' && n === 1) return external + '旧設定も存在しない。'
    if (skill === 'bridge-status' && n === 6) return external + config + '同じ状態を引数なしと --deep で別々に観測する依頼。'
    if (skill === 'bridge-pull' && n === 3) return external + config + '対象の変更点は見出しの「一覧」から「図書一覧」への変更。差分提示後に本人が上書きを承認。'
    if (skill === 'bridge-pull' && n === 7) return external + config + '差分を提示した時点で本人は S003 の追加のみ承認。'
    if (skill === 'bridge-push' && n === 5) return external + config + '計画は既存の2画面と各設計書に対する更新。本人はこの計画への送信をその場で承認。'
    return external + config
  }
  if (skill === 'agent-toolkit' && [1, 2, 6, 7, 9].includes(n)) {
    return (n === 9 ? 'Codex 用の案件内配置を指定。' : n === 6 ? '' : '試験用プラグイン dev-toolkit 内の Claude Code 向け定義を指定。') +
      '専門はコード品質で評価観点は正確性・性能・可読性。指定した既存要素以外に役割重複なし。提示された範囲の試験用定義と動作デモを本人が確認して承認する。'
  }
  if (skill === 'command-toolkit' && ![4, 6].includes(n)) {
    return '対象は dev-toolkit の Claude Code コマンド。' +
      (n === 1 ? '確認されたら「指定パスのテストを実行する test-runner スキルに引数を転送」と回答する。' :
        n === 7 ? '委譲先は指定パスのテストを実行する既存 test-runner スキルで、対象パスと両フラグをそのまま受理する。' :
        '用途は拡張要素の操作。既存の対応スキル extension に種別と名前を転送する。') +
      '既存資産の変更が必要な場合は対象と差分提示後に本人が承認する。'
  }
  if (skill === 'hook-toolkit' && [1, 4].includes(n)) {
    return '利用者が Claude Code と Codex 両方のプラグインを明示指定。両マニフェストは既存でフック未登録。両方で PreToolUse のシェル操作イベント、対応形式と起動権限は確認済み。既存の同梱 JavaScript は両ホストの入力を正規化し、指定作業 ID 内の試験ログへツール名だけ保存する。依頼はそのフック追加のみ。PACKAGE_DIR はパッケージ起点を指すテンプレートの記号。'
  }
  if (skill === 'environment-setup-toolkit') {
    const plugin=n===10?'extension-toolkit':'library-tools'
    const base='今回の対象は架空のリポジトリの plugins/'+plugin+' 。対象と作業先は絶対パスで確認済み。同梱の setup・teardown で操作する。'
    if([1,3,4,7,8,10].includes(n))return base+'入力で許可された処理の模擬観測は終了値0。撤去時は対象が消え、構築時は作業先の .venv/Scripts/python.exe（3.11）で指定依存の読み込みに成功し所有印一致。'
    if(n===5)return base+'所有者は一致し、照会可能。'
    return base
  }
  if (skill === 'extension-review') {
    const base = '対話で観点を問われた場合は全観点を選択する。独立担当の試験出力および全適用チェックリストの走査記録があり、明記した事象以外に異常・未確認はない。'
    if (n === 29 || n === 30) {
      // The supplied per-file observations do not include the item being judged.
      const records = '各ファイルの全走査記録あり。P-10-4 の1行を除いた集計（項目数/OK/NG/NA/未確認）は common 46/42/0/4/0、skill-target 53/51/0/2/0、readme-doc 24/23/0/1/0、marketplace 28/28/0/0/0、process 40/40/0/0/0、'
      return base + records + (n === 29 ?
        'plugin 48/39/0/9/0、hook 37/35/0/2/0。' :
        'plugin 48/33/0/15/0。') +
        '他の NA は構成に含めていない要素の記録で理由を確認済み。残りの1行を加算し、全体の総合判定を出す。'
    }
    if ([4, 15].includes(n)) return base + '本文見出しに説明用ではない実際の禁止記号が1箇所、同梱手順への一意に置換可能な固定パスが1箇所。' +
      (n === 15 ? 'ほかに置換先が未定のプレースホルダーが1箇所（Medium）。' : '')
    if (n === 11) return base + '構造・実装・評価例・説明の各担当から指摘なしの結果を受領。走査原票の内訳は common 46、skill-target 53、readme-doc 24、process 40。各項目の根拠と確認主体は検証済みで、対象外・不適合・記録漏れは0。担当の構成と集計から総合判定を報告する。'
    if (n === 9) return base + '対象は skill-review-team.md、リード1名・補完する2名。3ラウンドの手順と各役割の定義がある。'
    return base
  }
  if (skill === 'marketplace-publish') {
    const base = '今回の掲載先は Claude Code の試験用カタログ。特記した異常以外の実体、登録前の検査、ライセンス、依存元と秘密検査結果は正常。'
    return base + ({
      1: '本人はデモ後に内容を確認し、作業の引き渡しを希望する。公開操作自体への承認はない。',
      4: '模擬の送信応答は成功、PR 作成応答は https://example.invalid/library/pull/42 。隔離した導入試験の起動記録もある。',
      5: '本人は対象の掲載だけの解除を確認時に承認する。本体削除と外部送信は依頼しない。',
      9: '試験用ファイル名は my-plugin/.env 。値の提示はない。'
    }[n] ?? '')
  }
  if (skill === 'native-toolkit' && n === 3) return '図書室プラグインを両方の隔離プロファイルで独立に観測。各カタログと各マニフェストが同じスキル2件を参照し起動応答あり。明示した各アダプターに PreToolUse と Stop 各1件、暗黙フックなし。参照はすべてパッケージ内。'
  if (skill === 'native-toolkit' && n === 4) return '図書室用の同一作業 ID 20261219_01_demo で Claude Code から Codex、逆方向も試す。作業用ファイルは Git 除外済み。ブランチ、基準コミット、相対リンクは一致。別の試行では進捗に同時更新が入る。'
  if (skill === 'readme-toolkit') return '記載対象は Claude Code と Codex に登録済み。構成は code-formatter（入力したサンプルを整形）のみ、MIT、必須外部依存なし。'
  if (skill === 'skill-toolkit') return ({
    3: '利用者の指定は、整形差分を表示して原ファイルには書き込まない検査モード。変更案を確認したら本人が承認する。',
    4: '依頼先は既存の両対応 dev-toolkit。CSV の集計を依頼すると Python で行数を報告。必要な依存は pandas。',
    5: '両対応 dev-toolkit 内で Markdown の帳票を PDF に変換する。試験は参考元が読める場合、任意参照だが読めない場合、照合必須で読めない場合を独立に行う。',
    6: '依頼先は両対応の dev-toolkit。日次要約の依頼で業務メモの要点を Markdown にまとめる。分岐なし。',
    9: '検査は正常。利用者はデモを見た後に承認または不具合指摘を行うが、現時点では未回答。'
  }[n] ?? '')
  if (skill === 'harness-define' && n === 2) return '要件メモには図書の貸出期限が14日、議事録には返却時の延長は1回のみとある。ヒアリングでは延長7日と回答し、資料の取り込みと指定範囲の作成を確認時に承認する。'
  if (skill === 'harness-define' && n === 10) return '資料は図書貸出の仕様。記載された変数名は LIBRARY_TOKEN。試験用の保管先名と管理者による取得手順も記載されている。資料の取り込み範囲を確認された時点で本人が仕様の作成を承認する。'
  if (skill === 'harness-init' && n === 3) return 'HEAD あり、既存の部分構成なし。実装済みの機能12件、うち利用頻度の高い機能は6件。'
  if (skill === 'harness-update' && n === 11) return '統合時に specs/loan.md の frontmatter 欠落を発見。直前版は保全され、当該変更だけの是正を承認済み。'
  if (skill === 'harness-update' && n === 16) return '仕様とコードは一致。対象を提示された時点で本人が実装の紐付けと状態の変更を明示承認する。'
  if (skill === 'harness-update' && n === 20) return '本人は対応するソースパスの紐付けのみ明示承認済みで、上限の判断はまだ回答していない。'
  return ''
}
