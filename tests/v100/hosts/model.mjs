// 模擬のモデル。決めた手順どおりに道具を呼ばせ、ホストが送ってきた要求を記録する。ループバックだけで待ち受ける。
import { createServer } from 'node:http'

// steps の要素は { tool, input }、{ patch }（Codex の apply_patch）、{ text } のどれか。
export async function mockModel(host, steps) {
  const requests = []
  const side = []
  let turn = 0
  const server = createServer(async (request, response) => {
    let body = ''
    request.setEncoding('utf8')
    for await (const chunk of request) body += chunk
    const path = request.url.split('?')[0]
    const api = host === 'claude' ? '/v1/messages' : '/v1/responses'
    if (path !== api) {
      side.push({ method: request.method, path })
      return response.writeHead(404, { 'Content-Type': 'application/json' }).end('{"error":{"type":"not_found_error","message":"mock"}}')
    }
    const data = JSON.parse(body)
    const main = Array.isArray(data.tools) && data.tools.length > 0
    let step = { text: 'ok' }
    if (main) {
      requests.push(data)
      step = steps[turn] ?? { text: 'done' }
      turn++
    } else side.push({ method: request.method, path, model: data.model })
    const id = requests.length + side.length
    response.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' })
    const event = (type, rest) => response.write(`event: ${type}\ndata: ${JSON.stringify({ type, ...rest })}\n\n`)
    if (host === 'claude') {
      const block = step.tool ? { type: 'tool_use', id: `toolu_${id}`, name: step.tool, input: {} } : { type: 'text', text: '' }
      const delta = step.tool ? { type: 'input_json_delta', partial_json: JSON.stringify(step.input) } : { type: 'text_delta', text: step.text }
      event('message_start', { message: { id: `msg_${id}`, type: 'message', role: 'assistant', model: data.model, content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 10, output_tokens: 1 } } })
      event('content_block_start', { index: 0, content_block: block })
      event('content_block_delta', { index: 0, delta })
      event('content_block_stop', { index: 0 })
      event('message_delta', { delta: { stop_reason: step.tool ? 'tool_use' : 'end_turn', stop_sequence: null }, usage: { output_tokens: 5 } })
      event('message_stop', {})
    } else {
      const call = { id: `fc_${id}`, call_id: `call_${id}`, status: 'completed' }
      const item = step.patch !== undefined ? { type: 'custom_tool_call', ...call, name: 'apply_patch', input: step.patch }
        : step.tool ? { type: 'function_call', ...call, name: step.tool, arguments: JSON.stringify(step.input) }
          : { type: 'message', id: `msg_${id}`, role: 'assistant', content: [{ type: 'output_text', text: step.text }] }
      const base = { id: `resp_${id}`, object: 'response' }
      event('response.created', { response: { ...base, status: 'in_progress' } })
      event('response.output_item.added', { output_index: 0, item })
      event('response.output_item.done', { output_index: 0, item })
      event('response.completed', { response: { ...base, status: 'completed', output: [item], usage: { input_tokens: 10, output_tokens: 5, total_tokens: 15 } } })
    }
    response.end()
  })
  await new Promise((done, fail) => server.once('error', fail).listen(0, '127.0.0.1', done))
  return {
    requests, side, url: `http://127.0.0.1:${server.address().port}`,
    close() { server.closeAllConnections(); server.close() }
  }
}
