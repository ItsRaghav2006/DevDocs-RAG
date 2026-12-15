// Run from ui/ with Node 24, Edge, and the local Vite server. Start an isolated Phase 8 API at port 18008.
import { execFileSync, spawn } from 'node:child_process'
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

const profile = await mkdtemp(join(tmpdir(), 'devdocs-evaluation-'))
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

  const origin = process.env.DEVDOCS_BROWSER_ORIGIN ?? 'http://localhost:5173'
  const actual = process.env.DEVDOCS_PHASE8_API
  assert(actual === 'http://127.0.0.1:18008', 'Set DEVDOCS_PHASE8_API to the isolated fixture API')
  const id = 'phase8-'+Date.now()
  const kbPath = '/knowledge-bases/'+id
  const scope = { library: 'example', version: '1.0.0', release_id: 'v1', source_revision: 'rev1' }
  const sentence = 'The compass points north.'
  const source = { chunk_id: 'fixture-chunk', doc_id: 'fixture-doc', heading_path: ['Compass'],
    source: 'guide.md', text: sentence, token_count: 5, score: 1 }
  const verified = { decision: 'full', answer: sentence+' [S1]', sources: [source],
    reasons: ['static_support_only'], unresolved_claims: [],
    verification: { claims: [{ claim: { claim_id: 'c1', text: sentence },
      status: 'supported', reasons: ['literal_correspondence'] }],
    sources: [{ marker: '[S1]', provenance: 'verified', version: '1.0.0', source_revision: 'rev1' }] },
    corrections: [{ number: 1, accepted: true, reason: 'all_static_checks_passed', wall_ms: 1 }] }
  const requestJson = async (path, data) => {
    const response = await fetch(actual+path, data === undefined ? undefined : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
    })
    assert(response.ok, path+' returned '+response.status)
    return response.json()
  }
  await requestJson('/health')
  await requestJson('/knowledge-bases', { id, name: 'Phase 8 Browser Fixture '+id })
  // An explicit isolated root also supports the local API without Docker.
  // This creates only the intact-upload fixture needed by legacy migration.
  const fixtureRoot = process.env.DEVDOCS_PHASE8_KB_ROOT
  const fixtureCode =
    'from pathlib import Path; import hashlib, sys; from src.knowledge_base_records import DocumentStore; '+
    's=DocumentStore(Path(sys.argv[1])/sys.argv[2]); b=b"An intact legacy compass document."; '+
    'r=s.create("legacy.txt",".txt",hashlib.sha256(b).hexdigest(),len(b)); '+
    '(s.directory/r.internal_filename).write_bytes(b); print(r.id)'
  if (fixtureRoot) {
    const expected = resolve('..', 'data', 'research', 'phase10', 'browser-kbs')
    assert(resolve(fixtureRoot) === expected, 'Local fixture root must be the isolated Phase 10 directory')
  }
  const uploadId = fixtureRoot
    ? execFileSync('python', ['-c', fixtureCode, fixtureRoot, id], {
      encoding: 'utf8', cwd: resolve('..'),
    }).trim()
    : execFileSync('docker', ['exec', process.env.DEVDOCS_PHASE8_CONTAINER ?? 'devdocs-phase8-browser', 'python', '-c',
      fixtureCode, '/app/data/kbs', id], { encoding: 'utf8' }).trim()
  await requestJson(kbPath+'/versions', {
    ...scope, source: 'guide.md', text: sentence, document_key: 'compass',
  })
  const saved = await requestJson('/evaluation/experiments')
  assert(saved.experiments.some(row => row.id === 'phase4e'), 'Actual saved Phase 4E report is missing')

  let standardRequest, verifiedRequest, versionedRequest, searchRequest, diagnosticRequest
  let versionedSearchRequest
  let searchFailures = 1
  const mockPaths = []
  const fulfill = (requestId, body, status = 200) => rpc('Fetch.fulfillRequest', {
    requestId, responseCode: status, responseHeaders: [
      { name: 'Content-Type', value: 'application/json' },
      { name: 'Access-Control-Allow-Origin', value: origin },
      { name: 'Access-Control-Allow-Methods', value: 'GET,POST,OPTIONS' },
      { name: 'Access-Control-Allow-Headers', value: 'Content-Type' },
    ], body: Buffer.from(JSON.stringify(body)).toString('base64'),
  })
  const handle = async ({ request, requestId }) => {
    const url = new URL(request.url)
    const path = url.pathname
    if (request.method === 'OPTIONS') return fulfill(requestId, {})
    if (path === kbPath+'/ask') {
      standardRequest = JSON.parse(request.postData)
      return fulfill(requestId, { answer: verified.answer, answerable: true, sources: [source] })
    }
    if (path === '/ask/verified') {
      verifiedRequest = JSON.parse(request.postData)
      mockPaths.push(path)
      return fulfill(requestId, verified)
    }
    if (path === kbPath+'/versions/ask') {
      versionedRequest = JSON.parse(request.postData)
      mockPaths.push(path)
      return fulfill(requestId, { selection: { reason: 'explicit_version',
        groups: [{ scope }, { scope: { ...scope, version: '2.0.0', release_id: 'v2' } }] },
      answers: [verified, { ...verified, decision: 'abstain', answer: 'Evidence unavailable.',
        reasons: ['missing_or_conflicting_evidence'], unresolved_claims: ['Which compass version?'],
        sources: [], verification: null, corrections: [] }] })
    }
    if (path === kbPath+'/search') {
      searchRequest = JSON.parse(request.postData)
      if (searchFailures-- > 0) return fulfill(requestId, { detail: 'index is not built' }, 503)
      return fulfill(requestId, { results: [source], timings_ms: { total: 21 } })
    }
    if (path === kbPath+'/search/diagnostics') {
      diagnosticRequest = JSON.parse(request.postData)
      return fulfill(requestId, { trace: { stages: [
        { name: 'dense', candidate_count: 1, latency_ms: 5, candidates: [{
          chunk_id: 'fixture-candidate-hash', rank: 1, score: .9, rank_change: 1,
          rrf_contributions: { dense: .016 },
        }] },
      ] } })
    }
    if (path === kbPath+'/versions/search') versionedSearchRequest = JSON.parse(request.postData)
    const response = await fetch(actual+path+url.search, { method: request.method,
      ...(request.postData && { headers: { 'Content-Type': 'application/json' }, body: request.postData }) })
    return fulfill(requestId, await response.json(), response.status)
  }
  ws.onmessage = event => {
    const message = JSON.parse(event.data)
    if (message.id) {
      const callback = pending.get(message.id)
      pending.delete(message.id)
      if (message.error) callback.reject(new Error(message.error.message))
      else callback.resolve(message.result)
    } else if (message.method === 'Fetch.requestPaused') {
      void handle(message.params).catch(error => {
        if (!error.message.includes('Invalid InterceptionId'))
          void fulfill(message.params.requestId, { detail: error.message }, 500).catch(() => {})
      })
    }
  }
  const text = value => 'document.body.innerText.includes('+JSON.stringify(value)+')'
  const click = (selector, label) => evaluate('Array.from(document.querySelectorAll('
    +JSON.stringify(selector)+')).find(e => e.textContent.trim() === '+JSON.stringify(label)+')?.click()')
  const choose = (label, value) => evaluate('(() => {const e = Array.from(document.querySelectorAll("label")).find(e=>e.textContent.trim().startsWith('
    +JSON.stringify(label)+'))?.querySelector("select"); if (!e) throw Error("missing select"); e.value='
    +JSON.stringify(value)+'; e.dispatchEvent(new Event("change",{bubbles:true})); })()')
  const setValue = (selector, value, tag = 'HTMLInputElement') => evaluate('(() => { const e = document.querySelector('
    +JSON.stringify(selector)+'); Object.getOwnPropertyDescriptor('+tag+'.prototype,"value").set.call(e,'
    +JSON.stringify(value)+'); e.dispatchEvent(new Event("input",{bubbles:true})); })()')
  const goto = async (path, heading) => {
    await rpc('Page.navigate', { url: origin+path })
    await wait('document.querySelector("main h1")?.textContent.includes('+JSON.stringify(heading)+')')
  }
  const screenshotRoot = process.env.DEVDOCS_SCREENSHOTS
  const capture = async name => {
    if (!screenshotRoot) return
    await mkdir(screenshotRoot, { recursive: true })
    const result = await rpc('Page.captureScreenshot', { format: 'png' })
    await writeFile(join(screenshotRoot, name+'.png'), Buffer.from(result.data, 'base64'))
  }
  await rpc('Page.enable')
  await rpc('Runtime.enable')
  await rpc('Fetch.enable', { patterns: [{ urlPattern: 'http://localhost:8000/*' }] })
  await rpc('Emulation.setDeviceMetricsOverride', {
    width: 1440, height: 900, deviceScaleFactor: 1, mobile: false,
  })

  await goto('/evaluation', 'Evaluation Lab')
  await wait(text('Retrieval quality'))
  await choose('Historical comparison', 'phase4f')
  await wait(text('Cross-run metric deltas are unavailable'))
  await capture('01-evaluation-lab')
  await choose('Historical comparison', '')
  await wait(text('Retrieval quality'))
  assert((await requestJson('/evaluation/experiments/phase4e?download=true')).id === 'phase4e', 'export mismatch')
  await choose('Historical comparison', 'scifact')
  await wait(text('Cross-run metric deltas are unavailable'))
  await choose('Benchmark', 'scifact')
  await wait(text('native-unit-trec-linear-v1'))
  await choose('Metric', 'map@10')
  await wait(text('Quality versus response cost'))
  console.log('PASS actual catalog, quality metrics, incompatible history and export')

  await goto('/knowledge-bases', 'Knowledge Bases')
  await wait(text('Phase 8 Browser Fixture'))
  await capture('02-knowledge-bases')
  await click('summary', 'Documentation versions and provenance')
  await choose('Snapshot knowledge base', id)
  await wait(text('example 1.0.0'))
  await click('button', 'Register snapshot')
  for (const [name, value] of Object.entries({ library: 'example', version: '2.0.0',
    release_id: 'v2', source_revision: 'rev2', document_key: 'compass', source: 'guide.md' })) {
    await setValue('input[name="'+name+'"]', value)
  }
  await setValue('textarea[name=text]', 'The compass points to the north pole.', 'HTMLTextAreaElement')
  await click('button', 'Save immutable snapshot')
  await wait(text('Source snapshot registered.'))
  const snapshots = await requestJson(kbPath+'/versions')
  await choose('Before', snapshots.find(row => row.version === '1.0.0').snapshot_id)
  await choose('After', snapshots.find(row => row.version === '2.0.0').snapshot_id)
  await click('button', 'Compare snapshots')
  await wait(text('Content changed'))
  await evaluate('Array.from(document.querySelectorAll("button")).find(e=>e.textContent.trim()==="Inspect snapshot").click()')
  await wait(text('Snapshot SHA-256'))
  await evaluate('document.querySelector("main details").scrollIntoView()')
  await capture('02-source-snapshots')
  console.log('PASS actual snapshot registration and change detection')

  // Save through the normal UI, then verify the defaults on subsequent requests.
  await goto('/settings', 'Settings')
  await setValue('input[max="20"]', '3')
  await setValue('input[max="8000"]', '1400')
  await setValue('input[max="300"]', '90')
  await setValue('input[max="2"]', '2')
  await click('button', 'Save request defaults')
  await wait(text('Saved for this browser.'))

  await goto('/search', 'Search')
  await wait('document.querySelector("#search-kb option[value='+id+']") !== null')
  await evaluate('(() => {const e = document.querySelector("#search-kb"); e.value="'+id+'"; e.dispatchEvent(new Event("change",{bubbles:true}));})()')
  await choose('Retrieval strategy', 'versioned')
  await wait(text('Select library'))
  await choose('Library', 'example')
  await choose('Edition', '2.0.0')
  assert(await evaluate('getComputedStyle(document.querySelector("#search-query")).colorScheme === "dark"'),
    'Search field must use the dark native control palette')
  assert(await evaluate('document.querySelector("#search-query").autocomplete === "off"'),
    'Search should opt out of browser autofill')
  await setValue('#search-query', 'compass')
  await evaluate('document.querySelector("main form").requestSubmit()')
  await wait('Array.from(document.querySelectorAll("h2")).some(e => e.textContent.trim() === "Edition results")')
  await wait(text('example 2.0.0 · rev2'))
  assert(versionedSearchRequest.top_k === 3, 'Versioned Search did not use saved Top K')
  assert(await evaluate('Array.from(document.querySelectorAll("h2")).every(e => e.textContent.trim() !== "Search Results")'),
    'Versioned search must not render an empty generic Search Results panel')
  await choose('Retrieval strategy', 'vector')
  await evaluate('document.querySelector("main form").requestSubmit()')
  await wait(text('This knowledge base has no search index yet'))
  await evaluate('document.querySelector("main form").requestSubmit()')
  await wait(text('Capture diagnostic replay'))
  assert(await evaluate('Array.from(document.querySelectorAll("h2")).some(e => e.textContent.trim() === "Search Results")'),
    'Ordinary vector search must preserve its results panel')
  assert(searchRequest.top_k === 3, 'Search did not use saved Top K')
  await click('button', 'Capture diagnostic replay')
  await wait(text('dense · 1 candidates'))
  assert(diagnosticRequest.top_k === 3, 'Diagnostic replay did not preserve Search Top K')
  await evaluate('Array.from(document.querySelectorAll("details")).at(-1).open=true')
  await capture('03-search-diagnostics-fixture')
  console.log('PASS actual version-scoped search and mocked live vector diagnostics')

  await goto('/settings', 'Settings')
  await wait(text('API health: Healthy'))
  await setValue('input[max="8000"]', '1400')
  await click('button', 'Save request defaults')
  await wait(text('Saved for this browser.'))
  await capture('04-settings')
  await goto('/', 'Dashboard')
  await wait(text('saved experiments'))
  await wait(text(saved.experiments.length+' saved experiments'))
  await wait('Array.from(document.querySelectorAll("main button")).some(e => e.textContent.trim() === "Refresh" && !e.disabled)')
  await capture('05-dashboard')

  await goto('/chat', 'AI Chat')
  await wait('document.querySelector("#chat-knowledge-base option[value='+id+']") !== null')
  await evaluate('(() => {const e = document.querySelector("#chat-knowledge-base"); e.value="'+id+'"; e.dispatchEvent(new Event("change",{bubbles:true}));})()')
  const send = async question => {
    await setValue('textarea[aria-label="Your question"]', question, 'HTMLTextAreaElement')
    await wait('document.querySelector("button[aria-label=\'Send question\']")?.disabled === false')
    await evaluate('document.querySelector("main form").requestSubmit()')
  }
  await send('Which way does the compass point?')
  await wait(text(verified.answer))
  assert(standardRequest.top_k === 3, 'Standard Chat did not use saved Top K')
  await click('button', 'New conversation')
  await choose('Answer mode', 'verified')
  await send('Which way does the compass point?')
  await wait(text('Verification · full'))
  const assertVerifiedDefaults = request => {
    assert(request.top_k === 3 && request.policy.context_tokens === 1400 &&
      request.policy.timeout_seconds === 90 && request.policy.max_corrections === 2,
    'Verified request did not include the saved defaults')
  }
  assertVerifiedDefaults(verifiedRequest)
  await click('summary', 'Verification · full')
  await wait(text('Correction history'))
  await evaluate('Array.from(document.querySelectorAll("a[href^=\'#source-\']")).at(-1).click()')
  await wait(text('Provenance: verified'))
  const localReport = { answer: { answer: verified.answer },
    executions: [{ blocks: [{ block: 1, status: 'passed', reason: 'fixture_only' }] }] }
  await evaluate('(() => {const input=document.querySelector("input[type=file]"); const files=new DataTransfer(); files.items.add(new File(['+
    JSON.stringify(JSON.stringify(localReport))+'],"fixture.json",{type:"application/json"})); input.files=files.files; input.dispatchEvent(new Event("change",{bubbles:true}));})()')
  await wait(text('Block 1 · passed · fixture only'))
  await capture('06-verified-chat-fixture')
  await click('button', 'New conversation')
  await choose('Answer mode', 'versioned')
  await click('summary', 'Documentation editions')
  await wait(text('Select library'))
  await choose('Library', 'example')
  await choose('Edition', '1.0.0')
  await choose('Compare to', '2.0.0')
  await send('Compare the compass directions')
  await wait(text('Verification · abstain'))
  await wait(text('example 1.0.0 · v1'))
  assertVerifiedDefaults(versionedRequest)
  await capture('09-version-comparison-fixture')
  assert(mockPaths.includes(kbPath+'/versions/ask'), 'Edition comparison did not request the version API')
  console.log('PASS verified Chat, correction history, citation provenance, comparison and saved settings')

  await goto('/documents', 'Documents')
  await wait('Array.from(document.querySelectorAll("select option")).some(o => o.value === "'+id+'")')
  await evaluate('(() => {const e = Array.from(document.querySelectorAll("select")).find(s=>Array.from(s.options).some(o=>o.value==="'+id+'")); e.value="'+id+'"; e.dispatchEvent(new Event("change",{bubbles:true}));})()')
  await click('summary', 'Documentation versions and provenance')
  await wait(text('example 2.0.0'))
  await click('button', 'Snapshot an upload')
  await choose('Original upload', uploadId)
  for (const [name, value] of Object.entries({ library: 'example', version: '1.0.0',
    release_id: 'v1', source_revision: 'rev1', document_key: 'legacy-upload' })) {
    await setValue('input[name="'+name+'"]', value)
  }
  await click('button', 'Save immutable snapshot')
  await wait(text('Hash-checked upload'))
  await capture('07-documents-provenance')
  console.log('PASS Documents scoped provenance and Dashboard/Settings capability status')

  await rpc('Emulation.setDeviceMetricsOverride', { width: 390, height: 800, deviceScaleFactor: 1, mobile: true })
  await goto('/evaluation', 'Evaluation Lab')
  await wait(text('Retrieval quality'))
  await capture('08-evaluation-lab-mobile')
  assert(await evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Lab overflows mobile viewport')
  for (const [width, height] of [[768, 1024], [390, 800]]) {
    await rpc('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: true })
    for (const [path, heading] of [
      ['/', 'Dashboard'], ['/knowledge-bases', 'Knowledge Bases'], ['/documents', 'Documents'],
      ['/search', 'Search'], ['/chat', 'AI Chat'], ['/evaluation', 'Evaluation Lab'],
      ['/settings', 'Settings'],
    ]) {
      await goto(path, heading)
      assert(await evaluate('document.documentElement.scrollWidth <= innerWidth'),
        `${path} overflows ${width}x${height}`)
    }
    console.log(`PASS all seven routes at ${width}x${height} without horizontal overflow`)
  }
} finally {
  ws?.close()
  edge.kill()
}
