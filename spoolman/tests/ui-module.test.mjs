// SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The Spoolman snap-in against stand-ins for the AFC tile's components. Vue cannot mount in node,
// so each stand-in carries what the snap-in reads: its options, its extend, and the vnodes its
// render draws, shaped the way Vue 2.7 draws them.

import { test } from 'node:test'
import assert from 'node:assert/strict'

import spoolmanSnapIn from '../files/ui-modules/spoolman.mjs'

const SPOOLMAN_COMMANDS = { SH_CLEAR_ALL_SPOOLS: {}, SH_DETECT_SPOOLS: {}, SH_CLEAR_ACTIVE_SPOOL: {} }

function fakeComponent (options) {
  function FakeComponent () {}
  FakeComponent.options = options
  FakeComponent.extend = extension => fakeComponent({
    ...options,
    ...extension,
    computed: { ...options.computed, ...extension.computed },
    methods: { ...options.methods, ...extension.methods }
  })
  return FakeComponent
}

function componentVnode (component, children) {
  return { tag: 'vue-component-1', componentOptions: { Ctor: component, children } }
}

function elementVnode (tag, staticClass, children) {
  return { tag, data: { staticClass }, children }
}

function drawElement (tag, data, children) {
  return { tag, data, children: typeof children === 'string' ? [{ text: children }] : children }
}

function fakeApi (printer) {
  const sentScripts = []
  const notices = []
  const patches = []
  return {
    sentScripts,
    notices,
    patches,
    vue: { extend: options => fakeComponent(options) },
    printer,
    gcode: script => { sentScripts.push(script); return Promise.resolve() },
    notify: message => notices.push(message),
    patchTile: (sharedName, patcher) => patches.push({ sharedName, patcher })
  }
}

function patchedAfcTile (api, ownTile) {
  spoolmanSnapIn.setup(api)
  return api.patches[0].patcher(ownTile)
}

function drawnBy (component, fields) {
  const instance = { $options: component.options, $createElement: drawElement, $vuetify: { theme: { dark: false } }, ...fields }
  return component.options.render.call(instance, drawElement)
}

const divider = fakeComponent({ name: 'v-divider' })
const textField = fakeComponent({ name: 'v-text-field' })
const appSetting = fakeComponent({ name: 'app-setting' })

function settingWithField (modelExpression) {
  return componentVnode(appSetting, [{ ...componentVnode(textField, []), data: { model: { expression: modelExpression } } }])
}

function filamentDialogTree () {
  return componentVnode(fakeComponent({ name: 'app-dialog' }), [
    elementVnode('div', 'v-card__text', [
      settingWithField('material'),
      componentVnode(divider, []),
      settingWithField('weight'),
      componentVnode(divider, []),
      settingWithField('extruderTemp')
    ])
  ])
}

const filamentDialog = fakeComponent({
  computed: { disableSetBtn: () => true, currentWeight: () => 0, lane: () => null },
  render: filamentDialogTree
})

const laneBody = fakeComponent({
  computed: { spoolPercent: () => 0, spoolColor: () => '' },
  methods: { handleSelectSpool () { this.openedPicker = true } },
  render: () => elementVnode('div', '', [componentVnode(filamentDialog, [])])
})

const lane = fakeComponent({
  computed: { laneStatusClass: () => '', laneReady: () => true },
  render: () => elementVnode('div', 'afc-unit-lane', [componentVnode(laneBody, [])])
})

const hub = fakeComponent({ name: 'afc-card-unit-hub' })

function unitHeaderTree () {
  return elementVnode('div', '', [
    elementVnode('div', 'col', [elementVnode('h3', 'text-h6', []), elementVnode('div', 'spacer', []), componentVnode(hub, [])]),
    elementVnode('div', 'col', [componentVnode(lane, [])])
  ])
}

const unit = fakeComponent({ computed: { hubs: () => [], lanes: () => [] }, render: unitHeaderTree })

const afcTile = fakeComponent({ render: () => componentVnode(fakeComponent({ name: 'collapsable-card' }), [elementVnode('div', 'v-card__text', [componentVnode(unit, [])])]) })

function unitDrawnOnTile (api) {
  const tileTree = drawnBy(patchedAfcTile(api, afcTile), {})
  return tileTree.componentOptions.children[0].children[0].componentOptions.Ctor
}

function headerLabels (headerTree) {
  return headerTree.children[0].children.filter(vnode => vnode.tag === 'button').map(button => button.children[0].children[0].text)
}

function weightRowsOf (dialogTree) {
  return dialogTree.componentOptions.children[0].children
}

test('the snap-in runs in both UIs and claims no capability', () => {
  assert.equal(spoolmanSnapIn.id, 'spoolman-helper')
  assert.deepEqual(spoolmanSnapIn.uis, ['fluidd', 'mainsail'])
  assert.deepEqual(spoolmanSnapIn.capabilities, [])
})

test('setup patches the AFC tile', () => {
  const api = fakeApi({})
  spoolmanSnapIn.setup(api)
  assert.deepEqual(api.patches.map(entry => entry.sharedName), ['afc'])
})

test('the unit header shows the Spoolman buttons after the spacer, in order', () => {
  const api = fakeApi({ gcode: { commands: SPOOLMAN_COMMANDS } })
  const headerTree = drawnBy(unitDrawnOnTile(api), {})
  const headerChildren = headerTree.children[0].children
  assert.deepEqual(headerLabels(headerTree), ['Clear all spools', 'Detect spools', 'Clear active'])
  assert.equal(headerChildren[1].data.staticClass, 'spacer')
  assert.equal(headerChildren[2].tag, 'button')
  assert.equal(headerChildren.at(-1).componentOptions.Ctor, hub)
})

test('a printer without the helper keeps the header exactly as upstream drew it', () => {
  const api = fakeApi({ gcode: { commands: { G28: {} } } })
  const headerTree = drawnBy(unitDrawnOnTile(api), {})
  assert.deepEqual(headerTree.children[0].children.map(vnode => vnode.tag), ['h3', 'div', 'vue-component-1'])
})

test('only the commands the printer registered get a button', () => {
  const api = fakeApi({ gcode: { commands: { SH_DETECT_SPOOLS: {} } } })
  assert.deepEqual(headerLabels(drawnBy(unitDrawnOnTile(api), {})), ['Detect spools'])
})

test('the buttons follow the dark theme', () => {
  const api = fakeApi({ gcode: { commands: { SH_DETECT_SPOOLS: {} } } })
  const headerTree = drawnBy(unitDrawnOnTile(api), { $vuetify: { theme: { dark: true } } })
  assert.match(headerTree.children[0].children[2].data.class, /theme--dark/)
})

function clickButton (api, label, confirmAnswer) {
  globalThis.window = { confirm: () => confirmAnswer }
  const headerTree = drawnBy(unitDrawnOnTile(api), {})
  const button = headerTree.children[0].children.find(vnode => vnode.children?.[0]?.children?.[0]?.text === label)
  button.data.on.click()
}

test('clearing every lane asks first and sends nothing on a no', () => {
  const api = fakeApi({ gcode: { commands: SPOOLMAN_COMMANDS } })
  clickButton(api, 'Clear all spools', false)
  assert.deepEqual(api.sentScripts, [])
})

test('clearing every lane sends its command on a yes', () => {
  const api = fakeApi({ gcode: { commands: SPOOLMAN_COMMANDS } })
  clickButton(api, 'Clear all spools', true)
  assert.deepEqual(api.sentScripts, ['SH_CLEAR_ALL_SPOOLS'])
})

test('a refused command is shown to the user with the printer message', async () => {
  const api = { ...fakeApi({ gcode: { commands: SPOOLMAN_COMMANDS } }), gcode: () => Promise.reject({ code: 400, message: 'Unknown lane' }) }
  api.patches = []
  api.patchTile = (sharedName, patcher) => api.patches.push({ sharedName, patcher })
  clickButton(api, 'Detect spools', true)
  await new Promise(resolve => setImmediate(resolve))
  assert.deepEqual(api.notices, ['Unknown lane'])
})

function patchedChain (api) {
  const unitTree = drawnBy(unitDrawnOnTile(api), {})
  const patchedLane = unitTree.children[1].children[0].componentOptions.Ctor
  const patchedLaneBody = drawnBy(patchedLane, {}).children[0].componentOptions.Ctor
  const patchedDialog = drawnBy(patchedLaneBody, {}).children[0].componentOptions.Ctor
  return { patchedLane, patchedLaneBody, patchedDialog }
}

test('the tile patch reaches the lane, its body and its filament dialog', () => {
  const { patchedLane, patchedLaneBody, patchedDialog } = patchedChain(fakeApi({}))
  assert.notEqual(patchedLane, lane)
  assert.notEqual(patchedLaneBody, laneBody)
  assert.notEqual(patchedDialog, filamentDialog)
  assert.equal(patchedDialog.options.computed.currentWeight, filamentDialog.options.computed.currentWeight)
})

test('every redraw hands Vue the same patched component', () => {
  const api = fakeApi({})
  spoolmanSnapIn.setup(api)
  const patchedTile = api.patches[0].patcher(afcTile)
  const firstUnit = drawnBy(patchedTile, {}).componentOptions.children[0].children[0].componentOptions.Ctor
  const secondUnit = drawnBy(patchedTile, {}).componentOptions.children[0].children[0].componentOptions.Ctor
  assert.equal(firstUnit, secondUnit)
})

test('a component the snap-in does not know is left alone', () => {
  const api = fakeApi({})
  const tileTree = drawnBy(patchedAfcTile(api, afcTile), {})
  assert.equal(tileTree.componentOptions.Ctor.options.name, 'collapsable-card')
})

test('a lane with no Spoolman spool has no weight box and no divider before it', () => {
  const { patchedDialog } = patchedChain(fakeApi({}))
  const rows = weightRowsOf(drawnBy(patchedDialog, { lane: { spool_id: null } }))
  const fieldNames = rows.filter(row => row.componentOptions.Ctor === appSetting).map(row => row.componentOptions.children[0].data.model.expression)
  assert.deepEqual(fieldNames, ['material', 'extruderTemp'])
  assert.equal(rows.length, 3)
})

test('a lane on a Spoolman spool keeps its weight box, spool 0 included', () => {
  const { patchedDialog } = patchedChain(fakeApi({}))
  assert.equal(weightRowsOf(drawnBy(patchedDialog, { lane: { spool_id: 0 } })).length, 5)
})

test('Set does not wait for a weight', () => {
  const { patchedDialog } = patchedChain(fakeApi({}))
  const setButtonDisabled = patchedDialog.options.computed.disableSetBtn
  assert.equal(setButtonDisabled.call({ material: 'PLA', color: '#ffffff', weight: 0, $data: {} }), false)
})

test('Set still waits for a material and a colour, and refuses a negative weight', () => {
  const { patchedDialog } = patchedChain(fakeApi({}))
  const setButtonDisabled = patchedDialog.options.computed.disableSetBtn
  assert.equal(setButtonDisabled.call({ material: '', color: '#ffffff', weight: 0, $data: {} }), true)
  assert.equal(setButtonDisabled.call({ material: 'PLA', color: '', weight: 0, $data: {} }), true)
  assert.equal(setButtonDisabled.call({ material: 'PLA', color: '#ffffff', weight: -1, $data: {} }), true)
})

test('in Fluidd Set still refuses an unusable spool temperature', () => {
  const { patchedDialog } = patchedChain(fakeApi({}))
  const setButtonDisabled = patchedDialog.options.computed.disableSetBtn
  const fluiddDialog = { material: 'PLA', color: '#ffffff', weight: 0, $data: { extruderTemp: 0 } }
  assert.equal(setButtonDisabled.call({ ...fluiddDialog, extruderTemp: 210, bedTemp: null }), false)
  assert.equal(setButtonDisabled.call({ ...fluiddDialog, extruderTemp: Number.NaN, bedTemp: null }), true)
  assert.equal(setButtonDisabled.call({ ...fluiddDialog, extruderTemp: 210, bedTemp: -5 }), true)
})

test('the spool picker reads Spoolman again before it opens', () => {
  const { patchedLaneBody } = patchedChain(fakeApi({}))
  const events = []
  const laneBodyInstance = {
    $options: patchedLaneBody.options,
    $store: { dispatch: action => events.push(action) },
    set openedPicker (opened) { events.push(opened ? 'picker opened' : 'picker closed') }
  }
  patchedLaneBody.options.methods.handleSelectSpool.call(laneBodyInstance)
  assert.deepEqual(events, ['spoolman/init', 'picker opened'])
})

test('a lane body with no spool picker of its own gets none added', () => {
  const mainsailLaneBody = fakeComponent({
    computed: { spoolPercent: () => 0, spoolColor: () => '' },
    render: () => elementVnode('div', '', [])
  })
  const mainsailLane = fakeComponent({
    computed: { laneStatusClass: () => '', laneReady: () => true },
    render: () => elementVnode('div', '', [componentVnode(mainsailLaneBody, [])])
  })
  const api = fakeApi({})
  spoolmanSnapIn.setup(api)
  const patchedLane = api.patches[0].patcher(mainsailLane)
  const patchedBody = drawnBy(patchedLane, {}).children[0].componentOptions.Ctor
  assert.equal(patchedBody.options.methods.handleSelectSpool, undefined)
})
