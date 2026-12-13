import assert from 'node:assert/strict'
import test from 'node:test'
import { inspectPrompt, makeRun } from '../web/prompt.mjs'

const info = Object.fromEntries(['LoadImage', 'SaveImage', 'ImageBlend', 'PreviewImage', 'RandomReferenceImageSource', 'LoadImageDataSetFromFolder'].map(type => [type, { output_node: ['SaveImage', 'PreviewImage'].includes(type) }]))
const node = (class_type, inputs) => ({ class_type, inputs })
const graph = {
  1: node('LoadImage', { image: 'foreground.png' }),
  2: node('LoadImage', { image: 'background.png' }),
  3: node('ImageBlend', { image1: ['1', 0], image2: ['2', 0] }),
  4: node('SaveImage', { images: ['3', 0], filename_prefix: 'private/prefix' }),
  5: node('LoadImage', { image: 'disconnected.png' })
}
const photo = { name: 'source.png', subfolder: 'batch-source-123' }

test('each repeat has a unique workflow filename and changes only the chosen photo', () => {
  const plan = inspectPrompt(graph, info)
  assert.deepEqual(plan.sources, ['1', '2'])
  const create = () => makeRun(plan, 'folder/Test: blend.json', '2', photo)
  const a = create()
  const b = create()
  assert.equal(a['1'].inputs.image, 'foreground.png')
  assert.equal(a['2'].inputs.image, 'batch-source-123/source.png')
  assert.equal(graph['2'].inputs.image, 'background.png')
  assert.match(a['4'].inputs.filename_prefix, /^workflow-batches\/Test_ blend_[0-9a-f-]{36}$/)
  assert.notEqual(a['4'].inputs.filename_prefix, b['4'].inputs.filename_prefix)
  assert.equal(graph['4'].inputs.filename_prefix, 'private/prefix')
})

test('preview-only workflows save output, including folder and reference inputs', () => {
  for (const type of ['RandomReferenceImageSource', 'LoadImageDataSetFromFolder']) {
    const plan = inspectPrompt({ 1: node(type, { folder: 'original' }), 2: node('PreviewImage', { images: ['1', 0] }) }, info)
    const run = makeRun(plan, 'preview.json', '1', photo)
    assert.equal(run[2].class_type, 'SaveImage')
    assert.equal(run[1].inputs.folder, photo.subfolder)
    if (type === 'RandomReferenceImageSource') {
      assert.equal(run[1].inputs.selected_images, photo.name)
      assert.equal(run[1].inputs.favorite, 'None')
    }
  }
})

test('rejects missing, cloud, and disconnected photo inputs before submission', () => {
  assert.throws(() => inspectPrompt({ ...graph, 6: node('Missing', {}) }, info), /Missing/)
  assert.throws(() => inspectPrompt(graph, { ...info, ImageBlend: { api_node: true } }), /local/i)
  assert.throws(() => inspectPrompt({ 1: graph[1], 2: node('SaveImage', { images: ['3', 0], filename_prefix: 'x' }), 3: node('Blank', {}) }, { ...info, Blank: {} }), /image input/i)
})

test('multiple savers and equal basenames stay distinct across batches', () => {
  const nodes = { ...graph, 6: node('SaveImage', { images: ['3', 0] }) }
  const plan = inspectPrompt(nodes, info)
  const one = makeRun(plan, 'a/photo.json', '1', photo)
  const two = makeRun(plan, 'b/photo.json', '1', photo)
  const names = [one[4], one[6], two[4], two[6]].map(n => n.inputs.filename_prefix)
  assert.equal(new Set(names).size, 4)
  assert.ok(names.every(name => name.startsWith('workflow-batches/photo_out')))
})
