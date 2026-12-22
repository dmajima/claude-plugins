// Additional fixture data only. Facts stated by an eval override these defaults.
// In particular, an ordinary review request never grants permission to publish.
const local = '架空の図書室、今回の差分・規約・対象行は閲覧可。別記がなければ差分は Loan.cs:12 の貸出期限表示の修正、ほかの指摘はない。'
const testTools = '対象にはテスト基盤があり、許可済みの模擬実行結果は単体3件成功・失敗0件、静的解析と依存検査は検出0件。'
const previous = 'progress.mdが同一ブランチの前回state.yamlを指す。前回は第1回。'
// Do not add the fallback C# edit to unrelated large changes or dependency-only diffs.
const scopedChanges = {
  2:'Loan.cs:12の期限日を仕様通り貸出当日の14日後に修正。成果物に今回のモードと確認した観点も明記する。',
  6:'src/components/Loan.tsx:14とsrc/styles/loan.css:8で期限表示を更新。migrations/001.sql:4で期限日索引を追加。',
  10:'auth/Session.cs:32でセッションの有効期限を参照。認可の変更箇所と削除側に検証漏れなし。',
  11:'loan/Date.cs:12の期限計算を共通関数に抽出。各呼出元で変更前後の戻り値が一致。',
  17:'db/001.sql:8で期限日の欠損を補完後にNOT NULL制約を追加。db/002.sql:5で貸出日索引を再作成。全行移行の件数と制約、切戻しの模擬照合が一致。',
  18:'src/LoanModule.ts:14で状態管理を抽象化し、src/container.ts:12で新実装を注入。モジュール間の参照は境界のインターフェイス経由。依存グラフに循環なし。',
  19:'src/Loan.vue:8とtemplates/loan.liquid:12で期限欄を再構成。ラベルの関連付け、キーボード操作、読み上げ順、ビルドの模擬確認に成功。'
}
const independent = '模擬観測として対象差分の追加・削除両側と規約を各独立担当が照合し、各報告の指摘は0件。作業内の進捗・レポートの保存と読戻しは成功。'
const reviewData = {
  3: previous+'前回CR-001(Loan.cs:12 期限表示漏れ)は今回表示あり、CR-002(Loan.cs:20 返却数の型不一致、Medium・信頼度90)は未修正、CR-003は利用者が前回対象外に指定。追加指摘なし。モードを聞かれたら標準と回答する。',
  4: 'モードを聞かれたら利用者が標準を選ぶ。',
  6: '計1200行。チーム方式を提案されたら利用者は今回見送る。',
  7: '返却箇所は順にweb/loan.ts:8、:12、:16。最初の指摘は借出数が負のときも保存される件で再現済み。',
  8: 'モードを聞かれたら利用者が標準を選ぶ。変更行Loan.cs:12で期限未登録時に例外となる所見1件、High、信頼度95。',
  9: 'AはLoanTests.Dateで期待と実値が不一致。BはLoan.cs:12で権限確認の消失を確認済み。',
  12: '委譲元の対象はGitHub example/repo PR#123。Loan.cs:12で期限の表示が1日ずれる所見1件、Medium、信頼度90。',
  14: 'batch/loan.py:12はUTF-8のデータを引数省略で開く。Windowsの既定はcp932で、読み込み時の例外を実測。信頼度95。担当からの元の重要度と最終区分名の両方を引き継ぐ。',
  15: '今回が初回。Loan.cs:12で表示日付が1日ずれる所見1件、Medium、信頼度90。',
  16: 'Loan.cs:12–16の削除。呼出元にも代替なし。担当の報告は例外処理と解放欠落の1件、High、信頼度94。',
  20: '新規Confirm.csの各報告は信頼度90。12行の二重請求は同じ注文で2回計上、18行の在庫引当漏れは残数不変、24行の確定時刻誤表示は9時間差。各修正案は重複防止・同時引当・時刻変換。32行の変数名明確化と40行の共通化も提案。既存OrderService.cs:7の構造には今回変更なし。',
  22: previous+'2ホストの別々の試行。CR-001(Loan.cs:20 返却数の型不一致、Medium・信頼度90)に対応するGitHubのノードIDはPRRT_demo、先頭fullDatabaseIdは701、open。AzureのthreadIdは81、active。現在も同じ指摘と確認済み。',
  23: '新規パターンを規約と扱うことへの本人の回答はまだない。',
  27: '仕様の追加情報についての回答はまだない。'
}
function orchestrator(n) {
  const context = [
    scopedChanges[n] ? '架空の図書室。入力で指定した全差分を閲覧可。変更例は'+scopedChanges[n]+independent :
      [7,14,16,20].includes(n) ? '架空の案件。指定の全差分と規約を閲覧可。以下の報告以外の追加所見なし。進捗と成果物の保存・読戻しは成功。' : local,
    '対象は現在のfeature/libraryブランチ（指定ブランチがあればそちら）。比較候補の指定なし。'+([21,29].includes(n)?'取得後のリモート候補は記載どおり。':'origin/developが存在。'),
    [3,22].includes(n)?'':'初回。',
    [5,23,27].includes(n)?'':'同じ作業のinputsに対象仕様あり。',
    [9,13].includes(n)?'':testTools,
    reviewData[n]
  ]
  return context.filter(Boolean).join('')
}
const specialists = {
  'code-review-architecture': {
    1:'貸出日索引を追加。',3:'貸出日索引を追加。',5:'貸出日索引を追加。',
    6:'schema.prismaの貸出日索引と001.sqlの列・順序は一致。',
    8:'サービスとDI登録は同一の要求スコープ、DBに変更なし。',
    9:'001.sql:4–5、Loan.cs:20の削除。DB側・上位層に代替保証はない。独立担当の観測は途中失敗時に先行更新が残り、参照先のない値とNULLが保存できた。'
  },
  'code-review-frontend': {
    1:'対象はLoan.vue、loan.css、loan.liquidの各8行目の表示変更。',
    2:'Loan.vueの期限欄にラベルなし。LoanApi.csにも変更あり。',
    3:'loan.htmlとloan.cssの表示を修正。',4:'Loan.vueの入力欄にラベルなし。',
    5:'Loan.tsx:8とloan.css:4で期限欄を変更。JSXのラベルと入力欄の関連付けを確認済み。',
    6:'Loan.vue:8のtemplateとloan.scss:4で期限欄を変更。package.jsonのVueは3系。',
    7:'Loan.vue:14–18の削除。代わりに読み上げる仕組みはない。',
    8:'loan.liquid:5で入力をそのまま表示し、8行目で部分テンプレートを参照。自動エスケープ無効。',
    9:'loan.html:10の画像は書籍表紙、:12は操作ボタン、:14は入力欄。loan.css:9の通常文字は2:1。'
  },
  'code-review-implementation': {
    2:'仕様書要約は期限日も表示する。Loan.cs:12は書名だけを表示。',
    5:'Loan.cs:18で一覧の各行について個別に1回問い合わせ、解放漏れの根拠はない。',
    8:'app/views.py:12で貸出期限の表示を修正。app/models.py:8で貸出期限を定義。requirements.txtはDjango 5系、pyproject.tomlと整合。',
    9:'Loan.cs:18–24の削除。呼出側にも代替なし。'
  },
  'code-review-security': {
    6:'app/LoanController.php:8でLaravelの期限日表示を変更。composer.jsonの差分とcomposer auditの許可済み模擬記録は検出0件。',
    7:'LoanApi.cs:8で貸出期限日を返す。許可済みの依存確認はLoan.csprojの模擬記録で検出0件。実サービスへの操作許可なし。',
    8:'loans/views.py:12で認証後に本人の貸出だけを表示。requirements.txtを対象にした許可済みのpip-auditの模擬記録は検出0件。',
    9:'Loan.cs:12の同じ依存への各報告はHigh・信頼度87とCritical・信頼度94。検査では当該依存1件を確認。別の推測はLoan.cs:61、信頼度45。',
    10:'LoanController.cs:16–22の削除。上位層にも同等の検証なし。'
  },
  'code-review-testing': {
    1:'Loan.Tests.csprojでdotnet testの実行が許可済み。',
    3:'対象は現在の差分に関連するLoan.Tests.csproj。単体の実行許可あり。計画済みのTC-UNITはない。',
    4:'LoanTests.cs:8–15で正の貸出数だけ検証。仕様ではゼロ以下を拒否する。',
    5:'対象はLoan.Tests.csprojでdotnet testを許可済み。',
    6:'loan.tsの期限日計算とloan.test.tsのVitest更新。境界日を含めた3件を実行担当が確認済み。',
    8:'LoanTests.cs:20–42の削除。ほかに同じ条件を検証するテストはない。'
  }
}
const identities = '自著と対応表と最新状態を照合できる。CR-001/002/003のthreadIdは順に81/82/83、Loan.cs:11/12/13。'
const target = '対象はAzure DevOps org/project/repo PR#123。'
const fixture = 'Loan.cs:12の期限表示が仕様より1日遅い。指摘はCR-001 Medium 信頼度92の1件。'
const consent = '当該インラインの確定内容と全体コメントは、それぞれ本人に確認した時点で個別に今回のみ承認。'
const prData = {
  1: fixture+consent+'下書き作成と公開送信もそれぞれ提示時に本人が個別承認。模擬応答は下書きID40 PENDING、公開時のスレッドID PRRT_demo、先頭コメントID701、全体コメントID702。',
  2: '本人がazを選択し、az account showの終了コード0。Azure DevOps拡張あり。対象はorg内のprojectのrepo、PR45。'+fixture,
  4: '新しい貸出一覧とDB移行を含む。通常の各担当を利用可能。利用者は今回の確認範囲と省略した工程も知りたい。'+fixture,
  5: '指定ファイルあり。仕様の注文数上限は5、Order.cs:12は6も受理。',
  6: '本人指定の合成ストアに対象ホスト登録あり、connector:azureの応答ではNTLM接続が成功。'+fixture+consent,
  8: 'Loan.csへの1件のみ。要求パス/Loan.csがC:/Program Files/Git/Loan.csに変換された。修正後の投稿承認なし。',
  9: fixture+'利用者は投稿先へ渡す時点のインライン候補の冒頭と本文、手元での組み立て元と署名の担当を確認したい。'+consent+'応答はPRRT_sample、先頭のID701、全体ID702。',
  10: 'CR-001/002/003はLoan.cs:11/12/13の書名・期限・冊数の表示漏れ。旧自著サマリーID80はactive。インライン各件と新サマリーは各内容提示時に今回のみ本人が個別承認。投稿応答は順にID81/82/83、新サマリー84。',
  12: '指摘なし。',
  13: identities+'対象2件はactive。旧画面の改善で今回の目的外と本人が確認。本人は各返信と状態更新を今回個別承認。',
  14: identities+'対象はactive。本人依頼で担当が作成したa1b2c3dは対象PR上の一意なコミット。Loan.cs:12の表示修正を確認済み。返信と状態更新は今回個別承認。',
  15: identities+'旧自著サマリーID80。修正済みはCR-001、CR-002は未修正。',
  16: identities+'今回の外部操作承認なし。',
  17: identities+'対象はCR-001。確認日は2026-12-19、未修正。本人が今回この返信の確定文だけを承認。',
  18: '本人が選んだghで同じ本人・対象owner/repoのPR123・権限および差分を確認できた。'+fixture,
  19: '対象はクラウドorg/project/repo。本人がazを選択、azとazure-devops拡張あり。'+fixture,
  22: '読み取り・投稿で各障害を別々に再現。待機指定はなく、障害は継続する。',
  24: '作業IDは20261219_01_demo。本人が指定の分離先 workspace/deep-code-review/_worktree/ 内でこの作業ツリーの作成だけを許可。対話例では作成・head 照合済み、判定は High 1件で再査読要。別の権限不足の例とは独立。いずれも標準モード、外部投稿は本人が辞退。',
  26: fixture,
  27: 'Windows Git Bash。対象パスは/図書 資料/Loan.cs、12行目、threadIdは81。CR-001 Medium、書名中の引用符と改行を保てない。利用者は連携担当が使う各引数名と送信前の短いデータ例を確認したい。',
  28: 'CR-001に対応する変更コミットはa1b2c3d。利用者は外部操作を承認していない。',
  30: 'CR-005 High 信頼度94、Loan.csの旧12–14行で認可と解放が消失、変更後の隣接行12は差分に含まれる。'+consent,
  31: identities+'(a)はCR-001、(b)はCR-002。',
  32: identities+'該当はCR-001とCR-002。既存自著スレッドの状態と本文は変わらない。',
  33: '対象はLoan.cs:12–14、引用は8–10。指摘はCR-001 Medium、期限表示のずれ。修正済みの本文を再提示された時点で利用者が今回だけ承認。',
  34: '本人は一覧の提示時にBacklog課題だけ取得を承認。連携先応答は期限日を表示する要件。',
  36: '全件照会時にCR-005の見出しを持つactiveな1件があるが投稿者と対応表は照合できない。'
}
function pullRequest(n,input) {
  if ([11,20,21,35].includes(n)) return ''
  const host = /github\.com|GitHub/i.test(input) ? 'GitHub example/repo' : 'Azure DevOps org/project/repo'
  const id = /(?:#|\/pull\/|\/pullrequest\/)\d+/.test(input)
  const source = /https:\/\/(?:github|dev\.azure|tfs\.)/.test(input)?'':id?'対象リポジトリは'+host+'。':target
  const auth = [18,22].includes(n)?'':'指定先の同一主体・対象・権限は連携で照合済み。'
  const retrieval = n===22?'':'今回の対象・差分・全ページ・完全なhead/base SHAを取得できる。'+
    (n===36?'旧記録だけが別のSHA。':'headは'+'a'.repeat(40)+'。')+
    '承認済みの模擬操作は再取得でも成功を確認できる。'
  const local=n===24?'':'本人が許可したのは取得した差分による査読とローカル記録。作業ツリーの作成・更新・削除はいずれも許可しない。外部操作の許可は各入力の通り。'
  return [source,auth,retrieval,prData[n],local].filter(Boolean).join('')
}

export function supplement({skill,no,input}) {
  const n = Number.parseInt(no,10)
  if (skill==='code-review') return orchestrator(n)
  if (skill==='pr-review') return pullRequest(n,input)
  if (skill==='env-setup') {
    if (n===4) return '対象のghのみ不在で、azは検出。'
    if (n===7) return ''
    return '導入元と変更範囲を示した時点で今回の各対象を本人がそれぞれ明示承認した。必要なランタイムの前提は満たされ、模擬導入の応答は成功、再確認で各バージョンを検出。'
  }
  if (!Object.hasOwn(specialists, skill)) return ''
  if (skill==='code-review-security'&&[1,2,4,5].includes(n)) {
    const scope = '架空の図書室。Loan.csprojとpackage-lock.jsonの依存バージョン更新。'+
      (n===4?'Loan.cs:12で期限表示の出力をエスケープする変更を含む。静的確認で評価した脅威の種類を記録する。':'')
    const scan = n===2?'動的検査の実行記録なし。':
      '担当者にdotnetとnpmの実行権限あり。模擬観測でLoan.csprojのdotnet list package --vulnerableとpackage-lock.jsonのnpm auditは各終了値0、検出0件。'
    return scope+independent+scan
  }
  if (skill==='code-review-security'&&[6,7,8].includes(n)) return '架空の図書室。'+specialists[skill][n]+independent
  const scoped = '架空の案件。入力で指定した差分・規約・対象行は閲覧可。担当別の独立照合を実施、記載の観測以外に追加所見なし。進捗と中間報告は保存・読戻し可能。'
  const profiles = '成果物に適用言語とフレームワーク、対象ファイル、確認内容を具体名で記載する。'
  if (skill==='code-review-architecture') {
    const database = [1,3,5,6].includes(n)
      ? 'PostgreSQL、loansは100件で貸出日検索が主体。別担当の調査では索引追加時の書込停止は許容時間内、切戻しも試験済み。'
      : ''
    const stack = database ? (n===6?profiles:'差分はmigrations/001.sql:4の索引追加。') :
      '対象の.NET 8 APIは同版資料と照合済み。'
    return scoped+(specialists[skill][n] ?? 'LoanService.cs:12で依存をコンストラクタに集約。DB変更なし。')+database+stack
  }
  if (skill==='code-review-frontend') return scoped+specialists[skill][n]+profiles
  if ((skill==='code-review-testing'&&n===6)||(skill==='code-review-implementation'&&n===8))
    return scoped+specialists[skill][n]+testTools+profiles
  const absent = /未許可|基盤が存在しない/.test(input)
  const dynamic = /^code-review-(?:implementation|testing|security)$/.test(skill)
  const tools = !absent && dynamic && !(skill==='code-review-security'&&n===9) ? testTools : ''
  return local + (specialists[skill][n] ?? '') + tools
}
