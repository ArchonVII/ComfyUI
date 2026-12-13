const sourceTypes = new Set(['LoadImage', 'RandomReferenceImageSource', 'LoadImageDataSetFromFolder'])

export function inspectPrompt(prompt, info) {
  if (!prompt || typeof prompt !== 'object' || Array.isArray(prompt))
    throw new Error('Choose a ComfyUI workflow or API prompt JSON.')

  const outputs = []
  const previews = []
  for (const [id, node] of Object.entries(prompt)) {
    const type = node?.class_type
    const definition = Object.hasOwn(info, type) && info[type]
    if (!definition || !node.inputs) throw new Error('Unknown or missing node: ' + (type || id))
    if (definition.api_node) throw new Error(type + ' calls an external API. Choose a local workflow.')
    if (!definition.output_node) continue
    if ('filename_prefix' in node.inputs || type === 'SaveImage') outputs.push(id)
    else if (type === 'PreviewImage') previews.push(id)
    else if (/save|export/i.test(type)) throw new Error('Cannot set the output filename on ' + type + '.')
  }

  const saves = outputs.length ? outputs : previews
  if (!saves.length) throw new Error('No supported save or image preview output.')
  const stack = [...saves]
  const connected = new Set()
  while (stack.length) {
    const id = stack.pop()
    if (connected.has(id) || !Object.hasOwn(prompt, id)) continue
    connected.add(id)
    for (const value of Object.values(prompt[id].inputs)) {
      if (Array.isArray(value) && value.length === 2) stack.push(String(value[0]))
    }
  }
  const inputs = Object.keys(prompt).filter(id => connected.has(id) && sourceTypes.has(prompt[id].class_type))
  if (!inputs.length) throw new Error('No supported image input connected to a saved output.')
  return { prompt, sources: inputs, saves }
}

function safeName(value) {
  return Array.from(value.replace(/[<>:"/\\|?*%\x00-\x1f]/g, '_').trim())
    .slice(0, 98).join('').replace(/[. ]+$/, '') || 'workflow'
}

export function makeRun(plan, filename, sourceId, photo, varySeeds = false) {
  if (!plan.sources.includes(sourceId)) throw new Error('Choose an image input.')
  const prompt = structuredClone(plan.prompt)
  const source = prompt[sourceId]
  if (source.class_type === 'LoadImage') {
    source.inputs.image = photo.subfolder + '/' + photo.name
  } else if (source.class_type === 'RandomReferenceImageSource') {
    Object.assign(source.inputs, { source_mode: 'selection', favorite: 'None', folder: photo.subfolder, selected_images: photo.name })
  } else {
    source.inputs.folder = photo.subfolder
  }

  if (varySeeds) {
    for (const node of Object.values(prompt)) {
      for (const key of ['seed', 'noise_seed']) {
        if (typeof node.inputs[key] === 'number' && /sampler|randomnoise/i.test(node.class_type))
          node.inputs[key] = crypto.getRandomValues(new Uint32Array(1))[0]
      }
    }
  }
  const stem = safeName(filename.split(/[/\\]/).pop().replace(/\.json$/i, ''))
  const hash = crypto.randomUUID()
  for (const [i, id] of plan.saves.entries()) {
    const node = prompt[id]
    if (node.class_type === 'PreviewImage') node.class_type = 'SaveImage'
    if (node.class_type === 'VHS_VideoCombine') node.inputs.save_output = true
    const suffix = plan.saves.length > 1 ? '_out' + (i + 1) : ''
    node.inputs.filename_prefix = 'workflow-batches/' + stem + suffix + '_' + hash
  }
  return prompt
}
