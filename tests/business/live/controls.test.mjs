import assert from 'node:assert/strict'
import test from 'node:test'
import { check as compose } from './compose.mjs'
import { batches, check as review } from './review.mjs'

// Positive controls must pass before a mutation can count as a rejected answer.
function agenda(id, title, discussions, decision) {
  return { id, title, background: title, discussions, conclusions: [decision], specifications: [], concerns: [] }
}

function composed(noSummary) {
  return {
    basis: noSummary ? 'transcript' : 'topics',
    minutes: {
      version: '2.0',
      metadata: noSummary ? {
        source: 'ailead', title: '展示会準備', date: '2026-10-05', startTime: '10:00', endTime: '10:05', durationMinutes: 5,
        participants: [{ name: '森', role: 'host', organization: '朝波株式会社' }, { name: '谷', organization: '夕庭株式会社' }]
      } : {
        source: 'ailead', title: '配送運用会議', date: '2026-09-02', startTime: '13:00', endTime: '13:10', durationMinutes: 10,
        participants: [{ name: '木戸', role: 'host', organization: '七浜株式会社' }, { name: '島田', organization: '空野株式会社' }]
      },
      agendas: noSummary ? [
        agenda(1, '入口', ['森が混雑を懸念'], '入口は2か所'),
        agenda(2, '配布資料', ['森は紙の在庫がないためPDFを提案', '谷が賛成'], 'PDFに統一')
      ] : [
        agenda(1, '送料', ['島田が900円を提案', '木戸が小口客の減少を懸念'], '750円に決定'),
        agenda(2, '返品', ['木戸は電話では記録が残らないと説明'], '専用フォームに統一')
      ],
      actionItems: [{ id: 1, relatedAgendaId: 2, label: '担当作業', assignee: noSummary ? '谷' : '島田',
        deadline: noSummary ? '次回までに' : '9月8日までに', content: noSummary ? 'PDFを送る' : '案内文を作成する' }],
      nextMeeting: { date: noSummary ? '10月12日' : '9月10日', plannedAgendas: ['配布資料と案内文'], preparations: [] }
    }
  }
}

test('decision, action and original deadline wording', () => {
  for (const key of ['topics', 'noSummary']) {
    const item = composed(key === 'noSummary')
    const result = () => compose('compose-ailead', { [key]: item }).find(r => r.id.includes(key === 'topics' ? '/01_ailead_flow' : '/07_ailead_null_summary'))
    assert.ok(result().ok, result().detail)
    item.minutes.actionItems[0].content = key === 'topics' ? '案内文を破棄' : 'PDFを削除'
    assert.ok(!result().ok)
  }
  for (const [i, decision] of [[0, '750円案は見送り、900円に引き上げる'], [1, '専用フォームは採用せず電話受付を継続']]) {
    const topics = composed(false)
    topics.minutes.agendas[i].conclusions = [decision]
    assert.ok(!compose('compose-ailead', { topics }).find(r => r.id.endsWith('/01_ailead_flow')).ok)
  }
})

test('empty source summary still needs individual, timestamped comparisons for each agenda', () => {
  const batch = batches.find(b => b.name === 'review-sources')
  const { inputHashes } = JSON.parse(batch.prompt.trim().split('\n').at(-1)).I
  const log = { inputHashes, topics: 0, counts: [2, 2, 0, 0, 0, 0], rows: [
    ['展示会場', '北村の決定', '白波館', ['00:01:05']], ['来場上限', '森の決定', '42人', ['00:02:05']]
  ] }
  const result = { inputHashes, corrections: [], additions: [] }
  const accepted = patch => review(batch.name, { I: { release: true, result, log: { ...log, ...patch } } })
    .find(r => r.id.endsWith('/11_empty_summary')).ok
  assert.ok(accepted({}))
  assert.ok(!accepted({ counts: [0, 0, 0, 0, 0, 0] }))
  assert.ok(!accepted({ rows: [['展示会場・来場上限', '記載', '白波館・42人', ['00:01:05', '00:02:05']]] }))
  assert.ok(!accepted({ rows: log.rows.map(row => [...row.slice(0, 3), row[3][0]]) }))
})
