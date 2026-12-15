// Run from ui/ with Node 24, Edge, and the local Vite server. API calls are mocked.
import { spawn } from 'node:child_process'
import { mkdtemp, readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const profile = await mkdtemp(join(tmpdir(), 'devdocs-chat-layout-'))
const edgePath = process.env.EDGE_PATH ?? join(
  process.env['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe',
)
const edge = spawn(edgePath, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--remote-debugging-port=0',
  '--user-data-dir=' + profile, 'about:blank',
], { stdio: 'ignore', windowsHide: true })
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const assert = (condition, message) => { if (!condition) throw new Error(message) }

let ws
try {
  let port
  for (let attempt = 0; attempt < 100 && !port; attempt += 1) {
    try { port = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0].trim() }
    catch { await sleep(200) }
  }
  assert(port, 'Edge debugging port did not appear')

  const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()
  ws = new WebSocket(pages.find((page) => page.type === 'page').webSocketDebuggerUrl)
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject })

  let serial = 0
  const pending = new Map()
  const rpc = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++serial
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
  })
  const evaluate = async (expression) => {
    const result = await rpc('Runtime.evaluate', {
      expression, awaitPromise: true, returnByValue: true, userGesture: true,
    })
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.text)
    return result.result.value
  }
  const wait = async (expression, timeout = 15000) => {
    const deadline = Date.now() + timeout
    while (Date.now() < deadline) {
      if (await evaluate(expression)) return
      await sleep(100)
    }
    throw new Error(`Timed out waiting for ${expression}`)
  }

  const source = (number, long = false) => ({
    chunk_id: `chunk-${number}`, doc_id: `doc-${number}`, source: `guide-${number}.md`,
    heading_path: ['Guide', `Section ${number}`],
    text: long
      ? Array.from({ length: 45 }, (_, index) =>
        `Source ${number}, passage ${index + 1}: the copper compass points north.`,
      ).join('\n') + (number === 3 ? '\n' + 'X'.repeat(600) : '')
      : 'The copper compass points north.',
    token_count: long ? 450 : 6, score: 0.9,
  })
  const replies = [
    { answer: 'The copper compass points north [S1].', answerable: true,
      sources: [source(1)], timings_ms: { total: 1 } },
    { answer: '# Detailed answer\n\n' +
      Array.from({ length: 25 }, (_, index) =>
        `- Finding ${index + 1} comes from the guide [S${index % 3 + 1}].`,
      ).join('\n') + '\n\n```python\nprint("safe code example")\n```',
    answerable: true, sources: [source(1, true), source(2, true), source(3, true)],
    timings_ms: { total: 1 } },
  ]
  let askCount = 0
  const origin = process.env.DEVDOCS_BROWSER_ORIGIN ?? 'http://localhost:5173'
  const fulfill = (request, body, status = 200) => rpc('Fetch.fulfillRequest', {
    requestId: request.requestId, responseCode: status,
    responseHeaders: [
      { name: 'Content-Type', value: 'application/json' },
      { name: 'Access-Control-Allow-Origin', value: origin },
      { name: 'Access-Control-Allow-Methods', value: 'GET,POST,OPTIONS' },
      { name: 'Access-Control-Allow-Headers', value: 'Content-Type' },
    ],
    body: Buffer.from(JSON.stringify(body)).toString('base64'),
  })
  ws.onmessage = (event) => {
    const message = JSON.parse(event.data)
    if (message.id) {
      const callback = pending.get(message.id)
      pending.delete(message.id)
      if (message.error) callback.reject(new Error(message.error.message))
      else callback.resolve(message.result)
      return
    }
    if (message.method !== 'Fetch.requestPaused') return
    const request = message.params
    const path = new URL(request.request.url).pathname
    if (request.request.method === 'OPTIONS') void fulfill(request, {})
    else if (path === '/knowledge-bases') {
      void fulfill(request, [{ id: 'layout-test', name: 'Layout test', built_in: false }])
    } else if (path === '/knowledge-bases/layout-test/ask') {
      void fulfill(request, replies[Math.min(askCount++, replies.length - 1)])
    } else void fulfill(request, { detail: 'Unexpected test request' }, 404)
  }

  await rpc('Page.enable')
  await rpc('Runtime.enable')
  await rpc('Network.enable')
  await rpc('Fetch.enable', { patterns: [{ urlPattern: 'http://localhost:8000/*' }] })
  await rpc('Emulation.setDeviceMetricsOverride', {
    width: 1280, height: 760, deviceScaleFactor: 1, mobile: false,
  })
  await rpc('Page.navigate', { url: origin + '/chat' })
  await wait('document.querySelector("#chat-knowledge-base option[value=layout-test]") !== null')
  await evaluate('(() => { const select = document.querySelector("#chat-knowledge-base"); select.value = "layout-test"; select.dispatchEvent(new Event("change", { bubbles: true })); })()')
  await wait('document.querySelector("textarea[aria-label=\'Your question\']")?.disabled === false')

  const send = async (question, expectedReplies) => {
    await evaluate(`(() => {
      const input = document.querySelector('textarea[aria-label="Your question"]')
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(input, ${JSON.stringify(question)})
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })()`)
    await wait('document.querySelector("button[aria-label=\'Send question\']")?.disabled === false')
    await evaluate('document.querySelector("form").requestSubmit()')
    await wait(`document.querySelectorAll('details[id^="source-"]').length >= ${expectedReplies}`)
  }
  const geometry = () => evaluate(`(() => {
    const main = document.querySelector('main')
    const header = document.querySelector('header')
    const section = document.querySelector('section[aria-label="Conversation"]')
    const messages = section.querySelector('[aria-label="Messages"]')
    const form = document.querySelector('main form')
    const rect = (element) => element && {
      top: element.getBoundingClientRect().top,
      bottom: element.getBoundingClientRect().bottom,
    }
    return {
      viewportHeight: innerHeight,
      mainClientHeight: main.clientHeight, mainScrollHeight: main.scrollHeight,
      mainScrollTop: main.scrollTop, header: rect(header),
      messagesClientHeight: messages?.clientHeight,
      messagesScrollHeight: messages?.scrollHeight,
      messagesClientWidth: messages?.clientWidth,
      messagesScrollWidth: messages?.scrollWidth,
      messagesScrollTop: messages?.scrollTop,
      section: rect(section), messages: rect(messages), form: rect(form),
    }
  })()`)
  const checkLayout = async (label, expectScroll = false) => {
    const state = await geometry()
    console.log(label, JSON.stringify(state))
    assert(state.messages, `${label}: conversation has no dedicated scroll region`)
    assert(state.header.top >= 0 && state.header.bottom <= state.section.top,
      `${label}: header moved into the conversation`)
    assert(state.form.bottom <= state.viewportHeight + 1, `${label}: composer is below the viewport`)
    assert(state.messages.bottom <= state.form.top + 1, `${label}: messages overlap composer`)
    assert(state.messagesScrollWidth <= state.messagesClientWidth + 2,
      `${label}: long passage causes horizontal clipping`)
    assert(state.mainScrollHeight <= state.mainClientHeight + 2,
      `${label}: outer workspace scrolls instead of messages`)
    if (expectScroll) assert(state.messagesScrollHeight > state.messagesClientHeight + 50,
      `${label}: long passages did not create an internal scroll area`)
  }

  await checkLayout('desktop empty')
  await send('Short question', 1)
  await checkLayout('desktop short')
  await send('Detailed question', 4)
  await evaluate('document.querySelector("a[href^=\'#source-\']").click()')
  await wait('document.querySelector("details[id^=source-]")?.open === true')
  assert(await evaluate('Boolean(document.querySelector("section[aria-label=Conversation] h1") && document.querySelector("section[aria-label=Conversation] pre code"))'),
    'Markdown heading or code block disappeared')
  await evaluate('document.querySelectorAll("details[id^=source-]").forEach((card) => { card.open = true })')
  await checkLayout('desktop expanded', true)
  await evaluate('(() => { const cards = document.querySelectorAll("details[id^=source-]"); cards[cards.length - 1].querySelector("summary").click() })()')
  await wait('(() => { const cards = document.querySelectorAll("details[id^=source-]"); return !cards[cards.length - 1].open })()')
  await checkLayout('desktop source collapsed', true)
  await evaluate('(() => { const cards = document.querySelectorAll("details[id^=source-]"); cards[cards.length - 1].querySelector("summary").click() })()')
  await wait('(() => { const cards = document.querySelectorAll("details[id^=source-]"); return cards[cards.length - 1].open })()')
  await evaluate('(() => { const pane = document.querySelector("[aria-label=Messages]"); pane.scrollTop = pane.scrollHeight })()')
  await checkLayout('desktop scrolled', true)

  for (const [width, height] of [[390, 700], [320, 640], [320, 480], [900, 600]]) {
    await rpc('Emulation.setDeviceMetricsOverride', {
      width, height, deviceScaleFactor: 1, mobile: width < 600,
    })
    await sleep(150)
    await checkLayout(`${width}x${height} expanded`, true)
    await evaluate('(() => { const pane = document.querySelector("[aria-label=Messages]"); pane.scrollTop = pane.scrollHeight })()')
    await checkLayout(`${width}x${height} scrolled`, true)
    assert(await evaluate(`(() => {
      const pane = document.querySelector('[aria-label=Messages]').getBoundingClientRect()
      const cards = document.querySelectorAll('details[id^=source-]')
      const last = cards[cards.length - 1].getBoundingClientRect()
      return last.bottom <= pane.bottom + 1 && last.bottom > pane.top
    })()`), `${width}x${height}: last expanded source is clipped`)
  }
  console.log('PASS chat composer stays visible while long source passages scroll in Edge')
} finally {
  ws?.close()
  edge.kill()
}
