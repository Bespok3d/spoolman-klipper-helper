// SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
// SPDX-License-Identifier: AGPL-3.0-or-later
// The Spoolman helper's changes to the AFC tile, in Fluidd and in Mainsail alike: the Spoolman
// buttons in each unit header, a lane's weight box only on a lane with a Spoolman spool, and the
// spool picker reading Spoolman again each time it opens.
//
// The AFC tile draws its units, a unit its lanes, a lane its body and the body its filament dialog,
// each as a component of its own. The tile patch swaps each of them, as it is drawn, for a copy that
// does the same and then reshapes what it drew. A component is known by the computed values it
// owns, which neither UI renames when it is minified.

const SPOOLMAN_ACTIONS = Object.freeze([
  Object.freeze({ command: 'SH_CLEAR_ALL_SPOOLS', label: 'Clear all spools', askFirst: 'Clear the spool on every lane?' }),
  Object.freeze({ command: 'SH_DETECT_SPOOLS', label: 'Detect spools', askFirst: null }),
  Object.freeze({ command: 'SH_CLEAR_ACTIVE_SPOOL', label: 'Clear active', askFirst: null })
])

const SPACER_CLASS = /(^|\s)spacer(\s|$)/
const NO_ANSWER = 'No answer from the printer.'

const TILE_PATCH = Object.freeze({})
const UNIT_PATCH = Object.freeze({ reshape: withSpoolmanButtons })
const LANE_PATCH = Object.freeze({})
const LANE_BODY_PATCH = Object.freeze({ methods: laneBodyMethods })
const FILAMENT_DIALOG_PATCH = Object.freeze({ computed: filamentDialogComputed, reshape: withoutUnusableWeightBox })

const COMPONENT_PATCHES = Object.freeze([
  Object.freeze({ computedNames: ['hubs', 'lanes'], patch: UNIT_PATCH }),
  Object.freeze({ computedNames: ['laneStatusClass', 'laneReady'], patch: LANE_PATCH }),
  Object.freeze({ computedNames: ['spoolPercent', 'spoolColor'], patch: LANE_BODY_PATCH }),
  Object.freeze({ computedNames: ['disableSetBtn', 'currentWeight'], patch: FILAMENT_DIALOG_PATCH })
])

export default {
  id: 'spoolman-helper',
  title: 'Spoolman helper',
  capabilities: [],
  uis: ['fluidd', 'mainsail'],
  setup (api) {
    const context = { api, patched: new WeakMap() }
    api.patchTile('afc', ownTile => patchedComponent(componentConstructor(api.vue, ownTile), context, TILE_PATCH))
  }
}

function componentConstructor (vue, component) {
  return typeof component === 'function' ? component : vue.extend(component)
}

// The copy is made once per component, so each redraw hands Vue the same constructor and the
// component is updated in place instead of being thrown away and built again.
function patchedComponent (ownComponent, context, patch) {
  const known = context.patched.get(ownComponent)
  if (known) return known

  const patched = ownComponent.extend({
    computed: patch.computed?.(ownComponent) ?? {},
    methods: patch.methods?.(ownComponent) ?? {},
    render: renderPatched,
    spoolmanPatch: { ownComponent, context, patch }
  })
  context.patched.set(ownComponent, patched)
  context.patched.set(patched, patched)
  return patched
}

// Vue hands a component's own options to its instances, so the render finds what it needs there.
function renderPatched (createElement) {
  const { ownComponent, context, patch } = this.$options.spoolmanPatch
  const tree = ownComponent.options.render.call(this, createElement)
  visitVnodes(tree, vnode => reshapeVnode(vnode, this, context, patch))
  return tree
}

// The vnodes were just made by this render and are thrown away after it, so changing them in
// place is how a render function reshapes its own output.
function reshapeVnode (vnode, drawingComponent, context, patch) {
  if (patch.reshape) patch.reshape(vnode, drawingComponent, context)
  swapForPatchedComponent(vnode, context)
}

function visitVnodes (vnode, visit) {
  if (!vnode || typeof vnode !== 'object') return
  visit(vnode)
  ;(vnode.children ?? []).forEach(child => visitVnodes(child, visit))
  ;(vnode.componentOptions?.children ?? []).forEach(child => visitVnodes(child, visit))
}

function swapForPatchedComponent (vnode, context) {
  const ownComponent = vnode.componentOptions?.Ctor
  if (!ownComponent) return
  const rule = COMPONENT_PATCHES.find(candidate => ownsComputed(ownComponent, candidate.computedNames))
  if (rule) vnode.componentOptions.Ctor = patchedComponent(ownComponent, context, rule.patch)
}

function ownsComputed (component, computedNames) {
  const computed = component.options?.computed ?? {}
  return computedNames.every(name => name in computed)
}

// The Spoolman Klipper helper registers the SH_ gcode commands, and Klipper publishes every
// registered command in its gcode object, so a printer without that plugin offers none of them and
// the header stays exactly as upstream drew it.
function withSpoolmanButtons (vnode, unit, context) {
  const spacerIndex = (vnode.children ?? []).findIndex(isSpacer)
  if (spacerIndex < 0) return
  const buttons = availableActions(context.api).map(action => spoolmanButton(unit, context.api, action))
  vnode.children = [...vnode.children.slice(0, spacerIndex + 1), ...buttons, ...vnode.children.slice(spacerIndex + 1)]
}

function isSpacer (vnode) {
  return vnode?.tag === 'div' && SPACER_CLASS.test(vnode.data?.staticClass ?? '')
}

function availableActions (api) {
  const registered = api.printer?.gcode?.commands ?? {}
  return SPOOLMAN_ACTIONS.filter(action => action.command in registered)
}

// Vuetify's button is not registered by name in both UIs, so the button is drawn as the plain
// element Vuetify itself draws. $createElement always turns a text child into a text node.
function spoolmanButton (unit, api, action) {
  const createElement = unit.$createElement
  return createElement('button', {
    class: buttonClass(unit),
    attrs: { type: 'button' },
    on: { click: () => runSpoolmanAction(api, action) }
  }, [createElement('span', { class: 'v-btn__content' }, action.label)])
}

function buttonClass (unit) {
  const theme = unit.$vuetify.theme.dark ? 'theme--dark' : 'theme--light'
  return `v-btn v-btn--text v-btn--rounded v-size--small ml-2 ${theme}`
}

function runSpoolmanAction (api, action) {
  if (action.askFirst && !window.confirm(action.askFirst)) return
  api.gcode(action.command).catch(error => api.notify(errorText(error)))
}

// Both UIs reject a socket call with Moonraker's plain { code, message } record, not an Error,
// and with nothing at all when the socket is closed.
function errorText (error) {
  if (typeof error?.message === 'string') return error.message
  return error === undefined ? NO_ANSWER : String(error)
}

// The picker lists what the browser fetched from Spoolman when the page loaded, so a spool added
// in Spoolman after that was missing until a reload. Only Fluidd opens it from the lane body;
// Mainsail's picker reads Spoolman again by itself whenever it opens.
function laneBodyMethods (ownComponent) {
  if (!ownComponent.options.methods?.handleSelectSpool) return {}
  return { handleSelectSpool: selectSpoolWithFreshList }
}

function selectSpoolWithFreshList (...selection) {
  const ownSelectSpool = this.$options.spoolmanPatch.ownComponent.options.methods.handleSelectSpool
  this.$store.dispatch('spoolman/init')
  return ownSelectSpool.apply(this, selection)
}

// Upstream greys Set out until a weight is typed, but AFC Lite reports no lane weight and refuses
// SET_WEIGHT, so Set must not wait for a weight on any lane.
function filamentDialogComputed () {
  return { disableSetBtn: setButtonDisabled }
}

function setButtonDisabled () {
  return !this.material || this.weight < 0 || !this.color || hasUnusableTemperature(this)
}

// Only Fluidd's dialog asks for spool temperatures.
function hasUnusableTemperature (dialog) {
  if (!('extruderTemp' in dialog.$data)) return false
  const { extruderTemp, bedTemp } = dialog
  if (!Number.isFinite(extruderTemp) || extruderTemp < 0) return true
  return bedTemp !== null && (!Number.isFinite(bedTemp) || bedTemp < 0)
}

// AFC Lite refuses SET_WEIGHT, so on a lane with no Spoolman spool the weight box could only ever
// answer with an error. On a Spoolman spool the helper writes the weight to Spoolman.
function withoutUnusableWeightBox (vnode, dialog) {
  if (dialog.lane?.spool_id != null) return
  if (vnode.children) vnode.children = withoutWeightBox(vnode.children)
  if (vnode.componentOptions?.children) vnode.componentOptions.children = withoutWeightBox(vnode.componentOptions.children)
}

function withoutWeightBox (siblings) {
  const weightIndex = siblings.findIndex(isWeightSetting)
  if (weightIndex < 0) return siblings
  const firstRemoved = weightIndex > 0 && isDivider(siblings[weightIndex - 1]) ? weightIndex - 1 : weightIndex
  return [...siblings.slice(0, firstRemoved), ...siblings.slice(weightIndex + 1)]
}

// The setting row is known by the field it holds, bound to the dialog's weight, which stays the
// same in every language.
function isWeightSetting (vnode) {
  return (vnode?.componentOptions?.children ?? []).some(child => child?.data?.model?.expression === 'weight')
}

function isDivider (vnode) {
  return vnode?.componentOptions?.Ctor?.options?.name === 'v-divider'
}
