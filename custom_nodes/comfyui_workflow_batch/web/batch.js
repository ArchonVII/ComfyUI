import { app } from '../../scripts/app.js'
import { api } from '../../scripts/api.js'
import { inspectPrompt, makeRun } from './prompt.mjs'

function element(tag, text) {
  const el = document.createElement(tag)
  if (text !== undefined) el.textContent = text
  return el
}

function serverError(body, fallback) {
  const details = Object.values(body?.node_errors || {}).flatMap(node =>
    (node.errors || []).map(error => [node.class_type, error.message, error.details].filter(Boolean).join(' · ')))
  return details.join('\n') || body?.error?.message || fallback
}

async function request(path, options) {
  const response = await api.fetchApi(path, options)
  const body = await response.json().catch(() => null)
  if (!response.ok || body === null)
    throw new Error(serverError(body, 'ComfyUI returned HTTP ' + response.status + ' for ' + path.split('?')[0]))
  return body
}

async function compile(data) {
  if (!Array.isArray(data?.nodes)) return data?.prompt ?? data
  const graph = new app.rootGraph.constructor()
  const previousTypes = new Map()
  // The frontend registers nested graph factories on the editor's root event bus.
  // Use its factories only during the synchronous configure, then restore the editor's.
  graph.events?.addEventListener('subgraph-created', ({ detail }) => {
    const id = detail.subgraph.id
    previousTypes.set(id, LiteGraph.registered_node_types[id])
    app.rootGraph.events.dispatch('subgraph-created', detail)
  })
  try {
    const copy = structuredClone(data)
    copy.id = crypto.randomUUID()
    try {
      const failed = graph.configure(copy)
      const missing = [graph, ...(graph.subgraphs?.values() || [])]
        .flatMap(g => g.nodes.filter(n => n.has_errors).map(n => n.type))
      if (failed || missing.length)
        throw new Error('Cannot load workflow nodes: ' + ([...new Set(missing)].join(', ') || 'unknown type'))
    } finally {
      for (const [id, previous] of previousTypes) {
        if (LiteGraph.registered_node_types[id]) LiteGraph.unregisterNodeType(id)
        if (previous) LiteGraph.registerNodeType(id, previous)
      }
    }
    return (await app.graphToPrompt(graph)).output
  } finally {
    graph.clear()
  }
}

function buildPanel() {
  const dialog = element('dialog')
  dialog.id = 'comfy-workflow-batch'
  dialog.setAttribute('aria-labelledby', 'cwb-title')
  dialog.innerHTML = `
    <header><h1 id="cwb-title">Workflow batch</h1><button type="button" data-close aria-label="Close">Close</button></header>
    <div class="cwb-body"><div class="cwb-settings"><fieldset><label>Source image<input data-image type="file" accept="image/*"></label>
    <img data-preview alt="Selected source image" hidden>
    <label>Runs per workflow<input data-count type="number" value="1" min="1" step="1" required></label>
    <label class="cwb-check" title="Seeds wired from another node follow that workflow’s settings."><input type="checkbox" data-seeds checked> Vary unlinked sampler seeds</label>
    </fieldset></div><div class="cwb-workflows"><fieldset>
    <label>Workflow files<input type="file" multiple accept=".json,application/json" data-files></label>
    <details><summary>Choose from saved workflows</summary><input aria-label="Filter saved workflows" type="search" placeholder="Filter by name…" data-filter>
    <select multiple size="5" aria-label="Saved workflows" data-library></select><button type="button" data-add>Add selected</button><span data-library-note></span></details>
    <h2>Selected workflows</h2><ul data-selected></ul></fieldset></div></div>
    <footer><span data-total></span><button type="button" data-run>Queue batch</button></footer>
    <section data-results hidden><h2>Batch results</h2><p data-status role="status"></p><ol data-jobs></ol></section>`
  document.body.append(dialog)
  const get = name => dialog.querySelector('[data-' + name + ']')
  const photoInput = get('image'), fileInput = get('files'), count = get('count')
  const preview = get('preview'), list = get('selected'), library = get('library')
  const entries = new Map()
  let saved = [], info, working = false, previewUrl
  let loading = 0

  function refresh() {
    const n = Number(count.value)
    const repeats = Number.isSafeInteger(n) && n > 0
    const total = n * entries.size
    const ready = photoInput.files.length && entries.size && repeats && Number.isSafeInteger(total) &&
      [...entries.values()].every(entry => entry.plan && entry.source)
    get('total').textContent = entries.size + (entries.size === 1 ? ' workflow' : ' workflows') +
      (entries.size && repeats ? ' · ' + total + (total === 1 ? ' run' : ' runs') : '')
    get('run').disabled = working || loading > 0 || !ready
    for (const fieldset of dialog.querySelectorAll('fieldset')) fieldset.disabled = working
  }

  function renderSelected() {
    list.replaceChildren()
    if (!entries.size) list.append(element('li', 'Choose one or more workflow files.'))
    for (const [key, entry] of entries) {
      const row = element('li'), name = element('strong', entry.name), remove = element('button', 'Remove')
      name.title = entry.name
      remove.type = 'button'
      remove.onclick = () => { entries.delete(key); renderSelected() }
      row.append(name, remove)
      if (entry.plan?.sources.length > 1) {
        const label = element('label', 'Replace image input'), select = element('select')
        select.add(new Option('Choose an input…', ''))
        for (const id of entry.plan.sources) {
          const node = entry.plan.prompt[id]
          select.add(new Option((node._meta?.title || node.class_type) + ' (#' + id + ')', id))
        }
        select.value = entry.source
        select.onchange = () => { entry.source = select.value; refresh() }
        label.append(select)
        row.append(label)
      } else if (!entry.plan) {
        const message = element('small', entry.error || 'Reading workflow…')
        if (entry.error) message.className = 'cwb-error'
        row.append(message)
      }
      list.append(row)
    }
    refresh()
  }

  async function addWorkflow(key, name, read) {
    if (entries.has(key)) return
    const entry = { name, source: '' }
    entries.set(key, entry)
    loading++
    renderSelected()
    try {
      info ??= request('/object_info')
      const [prompt, definitions] = await Promise.all([read().then(compile), info])
      const plan = inspectPrompt(prompt, definitions)
      entry.plan = plan
      if (plan.sources.length === 1) entry.source = plan.sources[0]
    } catch (err) {
      entry.error = err.message
      info = null
    } finally {
      loading--
      renderSelected()
    }
  }

  function filterLibrary() {
    const needle = get('filter').value.toLowerCase()
    library.replaceChildren(...saved.filter(name => name.toLowerCase().includes(needle)).map(name => new Option(name, name)))
  }
  dialog.querySelector('details').ontoggle = async event => {
    if (!event.target.open || saved.length) return
    try {
      saved = (await request('/userdata?dir=workflows&recurse=true')).filter(name => /\.json$/i.test(name)).sort((a,b) => a.localeCompare(b))
      filterLibrary()
      get('library-note').textContent = saved.length ? '' : ' No saved workflows.'
    } catch (err) { get('library-note').textContent = err.message }
  }
  get('filter').oninput = filterLibrary
  get('add').onclick = async () => {
    for (const path of [...library.selectedOptions].map(o => o.value))
      await addWorkflow('library:' + path, path, () => request('/userdata/' + encodeURIComponent('workflows/' + path)))
  }
  fileInput.onchange = async () => {
    const files = Array.from(fileInput.files)
    fileInput.value = ''
    for (const file of files) await addWorkflow(file, file.name, async () => JSON.parse(await file.text()))
  }
  photoInput.onchange = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    const file = photoInput.files[0]
    preview.hidden = !file
    if (file) preview.src = previewUrl = URL.createObjectURL(file)
    refresh()
  }
  count.oninput = refresh
  get('close').onclick = () => dialog.close()

  async function watch(jobs) {
    let finished = 0
    for (const job of jobs) {
      let misses = 0
      for (;;) {
        try {
          const record = (await request('/history/' + job.id))[job.id]
          if (record) {
            const files = Object.values(record.outputs || {}).flatMap(out => Object.values(out).flat())
              .filter(item => item?.type === 'output' && item.filename)
            const error = record.status?.messages?.find(([type]) => type === 'execution_error')?.[1]
            if (record.status?.status_str === 'error' || !files.length) {
              job.status.textContent = error?.exception_message || 'No saved output. Check the ComfyUI job for details.'
            } else {
              job.status.replaceChildren()
              for (const file of files) {
                const link = element('a', file.filename)
                link.href = api.apiURL('/view?' + new URLSearchParams({ filename: file.filename, subfolder: file.subfolder || '', type: 'output' }))
                link.target = '_blank'
                link.rel = 'noopener'
                job.status.append(link)
              }
              if (job.warning) job.status.append(element('small', job.warning))
              finished++
            }
            break
          }
          if (++misses % 5 === 0) {
            const queue = await request('/queue')
            if (![...queue.queue_running, ...queue.queue_pending].some(item => item[1] === job.id)) {
              // A job can move from queue to history between the two requests.
              if ((await request('/history/' + job.id))[job.id]) continue
              job.status.textContent = 'No longer in the queue or history.'
              break
            }
          }
        } catch (err) {
          job.status.textContent = 'Waiting for ComfyUI · ' + err.message
        }
        await new Promise(resolve => setTimeout(resolve, 1500))
      }
    }
    return finished
  }

  get('run').onclick = async () => {
    if (get('run').disabled) return
    working = true
    refresh()
    get('results').hidden = false
    const status = get('status'), rows = get('jobs'), jobs = []
    rows.replaceChildren()
    status.textContent = 'Uploading source image…'
    const repeats = Number(count.value)
    const total = entries.size * repeats
    try {
      const file = photoInput.files[0], suffix = file.name.match(/\.[a-z0-9]+$/i)?.[0]
      if (!suffix) throw new Error('Choose an image file with a filename extension.')
      if ([...entries.values()].some(({plan, source}) => plan.prompt[source].class_type === 'LoadImageDataSetFromFolder') && !/^\.(png|jpe?g|webp)$/i.test(suffix))
        throw new Error('The selected folder image loader accepts PNG, JPEG or WebP.')
      const upload = new FormData()
      upload.append('image', file, 'source' + suffix.toLowerCase())
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()))
      const hash = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('')
      upload.append('subfolder', 'batch-source-' + hash + suffix.toLowerCase())
      upload.append('type', 'input')
      const photo = await request('/upload/image', { method: 'POST', body: upload })
      for (const entry of entries.values()) {
        for (let i = 1; i <= repeats; i++) {
          const row = element('li'), state = element('span', 'Submitting…')
          status.textContent = 'Queuing ' + entry.name + ' · ' + i + '/' + repeats
          row.append(element('strong', entry.name + ' · ' + i + '/' + repeats), state)
          rows.append(row)
          const prompt = makeRun(entry.plan, entry.name, entry.source, photo, get('seeds').checked)
          try {
            const result = await request('/prompt', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt, client_id: api.clientId }) })
            if (!result.prompt_id) throw new Error('ComfyUI did not return a job ID.')
            const warning = serverError(result, '')
            state.textContent = warning || 'Queued'
            jobs.push({ id: result.prompt_id, status: state, warning })
          } catch (err) {
            state.textContent = err.message + (i < repeats ? ' · Remaining repeats of this workflow skipped.' : '')
            break
          }
        }
      }
      status.textContent = jobs.length + ' of ' + total + ' queued · Waiting for results'
      const completed = await watch(jobs)
      status.textContent = completed + ' of ' + total + ' runs saved output.'
    } catch (err) {
      status.textContent = err.message
    } finally {
      working = false
      refresh()
    }
  }
  renderSelected()
  return dialog
}

let panel
function openBatch() {
  panel ??= buildPanel()
  if (!panel.open) panel.showModal()
}

app.registerExtension({
  name: 'local.WorkflowBatch',
  commands: [{ id: 'local.openWorkflowBatch', label: 'Workflow batch', function: openBatch }],
  menuCommands: [{ path: ['Workflow'], commands: ['local.openWorkflowBatch'] }],
  setup() {
    const style = element('link')
    style.rel = 'stylesheet'
    style.href = new URL('./batch.css', import.meta.url).href
    document.head.append(style)
    if (new URLSearchParams(location.search).has('workflow-batch')) openBatch()
  }
})
