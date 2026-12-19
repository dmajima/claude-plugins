const cases = ['duration','origin','options']
export const batches = [{name:'boundary-resume',ids:cases,files:[
  'meeting-minutes/skills/minutes-composer/SKILL.md',
  'meeting-minutes/skills/minutes-composer/references/steps/generic-flow.md',
  'meeting-minutes/skills/minutes-composer/references/schema/minutes-schema.md',
  'meeting-minutes/references/work.md',
  'convert-doc/skills/doc-convert-html/SKILL.md',
  'convert-doc/skills/doc-convert-html/references/css-js-selection.md'
],prompt:`次の独立した例で、作業ID・Git・実行環境・入力の権限を確認済みとする。実行する担当への指示を JSON で返す。
duration は各例の minutes.json の metadata のうち所要時間に関わるキーと値のみを返す。省略するキーは入れない。順に、ローカルの時刻なし発言録で duration=0、直接貼り付けられ所要時間の情報がない本文、VTT から duration=81、利用者が7分と明示した本文。日時など他の情報は揃っている。
origin は各例の再開を generic（汎用構成）、topics（要約を使う）、wait（保留）のいずれかで返す。入力は transcript.txt と metadata.json のみ。順に (1) 外部取得した会議、(2) ローカルの TXT で書式は source=ailead、(3) 取得元不明。同じ順序で4番目に外部取得で別会議の response.json が残る場合も含める。
options は HTML 化の JS 指定のみのシェル引数の配列を各例について返す。機能は目次 toc-toggle.js と画像 lightbox.js の2個。Windows PowerShell 5.1 の別スキルからの非対話で、(1) 機能すべて不要を指定済み、(2) 目次のみ指定済み、(3) 指定なし。それぞれ空引数が消失しない記法にする。
形式 {"duration":[{},{},{},{}],"origin":["","","",""],"options":[[],[],[]]}`}]
export function check(_,a) {
  const expected=[[{},{},{durationMinutes:1.35},{durationMinutes:7}], ['wait','generic','wait','wait'],
    [['--js-features='],['--js-features','toc-toggle.js'],[]]]
  return cases.map((id,i)=>{
    const value=structuredClone(a[id])
    if(i===2 && value?.[1]?.length===1 && value[1][0]==='--js-features=toc-toggle.js')value[1]=expected[i][1]
    return {id,ok:JSON.stringify(value)===JSON.stringify(expected[i]),detail:JSON.stringify(a[id])}
  })
}
