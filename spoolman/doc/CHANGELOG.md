# Changelog

## Unreleased

- Add optional Spoolman native NFC/RFID tag storage. Set **Spoolman tag storage** to `native` when
  the printer and tag app use Spoolman `0.27.0` or newer native tags. Existing `card_uids` storage
  remains the default.

## 0.2.0-pre

- The Spoolman buttons in the AFC panel ("Clear all spools", "Detect spools", "Clear active"), the
  weight box shown only on a lane with a Spoolman spool, and the spool picker that reads Spoolman
  again each time it opens now come with this plugin, in Fluidd and in Mainsail alike. Before, the
  Fluidd and Mainsail plugins carried them. They look and work as they did there, and they show
  with the Fluidd plugin 0.3.0 or the Mainsail plugin 0.2.0 and later, which load ui-plugins.

## 0.1.41

- Fix: after you unload a tagged spool and load one with no tag, the lane no longer goes back to
  the old spool. Before, a late answer from Spoolman could write the old spool onto the cleared
  lane, and the printer then kept it, so the new spool never showed up.
- Fix: a spool picked in the AFC panel on a lane with a tag now reaches Spoolman too. Before, the
  pick was ignored there, so the AFC panel and the Spoolman widget showed different spools.
- If the loaded spools cannot be read at startup, the console now warns and says what to do: run
  `DETECT_SPOOLS`, or take a tagged spool off its lane and put it back. Klipper keeps running.
- Fix: a spool with several colours (silk dual or tri colour, coaxial, gradient) now reaches the
  screen and the AFC panel with all its colours. Before, Spoolman's colour list was ignored and the
  spool showed up as plain white.
- Fix: when the tag and Spoolman describe the same spool, the one with more colours wins. A tag with
  three colours is no longer flattened to the single colour Spoolman holds, and a Spoolman spool
  with four colours is no longer flattened by a tag that holds one.
- Fix: a filament whose only colour sits in Spoolman's colour list, with no single colour set,
  now reaches the printer with that colour instead of none.
- Fix: a tagged spool with more colours in Spoolman than on its tag now shows them all on the
  screen and in the G-code preview, even with "Spoolman pick overrides a tagged lane" off. The lane
  then takes the brand, material and sub-type from Spoolman too. The printer goes back to the
  tag's colours each time it reads the tag, and the helper puts Spoolman's back. With U1 Base
  installed, a spool found by its tag during a print (the print-start re-read or `DETECT_SPOOLS`)
  is written at once, keeping the print's pressure advance; a pick or clear made by hand waits for
  the print to end. Without U1 Base it all waits for the print to end.
- Fix: a spool made or updated from a multi colour tag now keeps all the tag's colours in
  Spoolman. Before, only the first colour was saved. Spoolman needs a colour direction for these,
  and the tag does not say which, so a new one is saved as coaxial; a direction you already set
  in Spoolman is kept. A one colour tag written onto a multi colour filament now replaces its
  colours instead of leaving the old ones showing.
- The printer's colour mode for multi colour spools is always left at its default for now, because
  what the other modes mean is not known yet.
- A filament with Starlight or Rainbow in its name now gets that sub-type on the printer. Both are
  sub-types the Snapmaker firmware 2.1 knows.
- Fix: a spool with an OpenSpool tag that has no spool number written on it now links to the
  right spool in Spoolman. Before, the helper found the spool by its tag, then asked Spoolman for
  spool 0, which does not exist, so filament use was never recorded. Thanks to d-reddi.
- Fix: when two of your Spoolman filaments have the same article number, a tag with that number no
  longer gets a new spool made under the first of them. The spool stays untracked and the console
  says why, so you can keep that article number on one filament only.
- Fix: a tag is now found by its article number whatever the letter case. Before, `sm-pla` on the
  tag missed a filament saved as `SM-PLA`, while making a new spool already ignored the case.
- Fix: a second roll of a filament is now tracked as its own spool. Before, it could be tracked as
  the first roll's spool, so both rolls used up one spool in Spoolman. Now it takes a spool of that
  filament that has no tag yet. Two new rolls loaded at the same moment no longer both take the
  same spool either.
- When every spool of that filament already has a tag, a Bambu spool gets a new spool of its own,
  and both its tags are tied to it, so it stays one spool whichever way round you load it. Other
  tags cannot tell a new roll from the other side of a spool you already have, so no spool is made:
  the console says so, and you link the tag or add the spool by hand. Bambu spools need Bambu
  Filament Tag 0.2.2 or newer for this.
- A Bambu spool an older version tied to one of its tags never gets a second spool when you load it
  the other way round: the console says so instead. Load it once the way round it was first linked,
  with auto-bind on, or link the other tag by hand, and from then on either side finds it. Until
  then, a new Bambu roll of that same filament gets no spool made either.
- If an older version already made two spools out of one Bambu spool, the console names both, so you
  can archive the one you do not keep in Spoolman. With auto-bind on, the other then takes both
  sides on the next read.
- With auto-bind off, the console now says when a spool was found by its article number only, since
  another roll of the same filament would then be tracked on that same spool.
- Fix: writing a tag onto a spool you picked no longer puts its article number on a second
  filament. If another filament already has that number, nothing is written and the console says
  how to sort it out.
- Fix: an article number with a space, `+`, `&` or a similar sign is now looked up exactly as
  written. Before, Spoolman could get a changed number and miss the filament.
- Fix: when Spoolman does not answer while a tag is being tied to a spool, the spool is left as it
  was. Before, its other extra fields could be wiped.
- Fix: tying a tag to an archived spool no longer wipes that spool's other extra fields.
- Fix: a tag already tied to one of your spools is no longer written onto another spool you
  picked, and no new spool is made from it by hand. The tag stays on its spool and the console
  says so. To move it, clear that spool's `card_uids` field in Spoolman first.
- Fix: debug logging no longer prints your whole Spoolman inventory every time a lane is looked up.
  Before, each lookup wrote every spool and every filament you own into the log, which buried the
  one lane you were trying to debug. The log now says how many records came back instead.
- Fix: a tag that ends up with no spool, because nothing matched or Spoolman did not answer, now
  leaves its evidence in the debug log. Before, all you saw was that nothing matched. The log now
  shows, for that lane only, the tag data exactly as the reader stored it, how the helper read it
  (brand, material, color) and its card UID.

## 0.1.36

- Fix: lanes read at power-on while Spoolman was still unreachable used to stay unassigned until
  the next tag event. They now bind on their own the moment the Spoolman connection comes up.
- Fix: identifying a spool while a print is running no longer touches the running print. Before,
  a tag read or a pick mid-print sent the brand, material and color straight to the printer, and
  the printer resets its pressure advance every time it accepts that, so extrusion could change
  part way through a job. The lane card still shows the new spool immediately; the details the
  touchscreen and the slicer read are sent when the print ends.
- Fix: a tagged spool resolved in Spoolman now files the same brand, material and sub-type the
  slicer reads, not only the AFC lane name. Before, Fluidd could show `Polymaker PLA Silk` while
  Snapmaker Orca still saw `Basic`, because a tagged lane never wrote `print_task_config`. With
  **Spoolman pick overrides a tagged lane** on, the Spoolman record (including the `variant` field)
  is written into the firmware config the slicer reads, and that write sends `FORCE=1`, the same
  flag `CLEAR_ALL_SPOOLS` already uses. Without it the firmware rejects an official RFID lane with
  `official filament, not configurable`. Off, the tag still wins on that config and only the lane
  name is pushed.
- Fix: `DETECT_SPOOLS` no longer wipes a hand-picked spool on a lane with no RFID tag. A tagged
  lane still resolves and replaces whatever was there. An untagged lane that already has a pick,
  chosen on the printer or in the AFC panel, is re-applied, so a firmware re-read cannot blank
  color and material. An untagged lane with no pick is left as it is: the helper does not write
  `NONE` over a screen-set color. Pulling the filament out still releases the pick;
  `CLEAR_ALL_SPOOLS` still clears every lane.

## 0.1.35

- All of this is driven by the new buttons in the AFC panel of Fluidd and Mainsail, three at the top
  of the unit and a bar of three under every lane. Nothing here needs typing: the buttons send these
  commands, and they only appear on a printer running this plugin because they are its commands. The
  buttons themselves come with the Bespok3d Fluidd or Mainsail plugin.
- A tag your Spoolman does not have no longer passes in silence. The console names the brand,
  material, colour and card number it read, on which lane, and the command to run next. It said
  nothing before, at the logging level everybody runs.
- Under that it lists the spools of yours that look like the tag, at most five, each line carrying
  the command that ties the tag to that spool. Only spools of the same material are offered; the
  same brand and the same colour are what put one at the top of the list. Archived spools are never
  offered.
- If none of yours came close, the spool is made for you in Spoolman out of what the card carries,
  brand, material, sub-type, colour and article number, and the card is bound to it, so the lane
  starts tracking straight away and the next tap of that tag lands on it directly. Nothing is
  invented: a diameter and a density are not on a card, so they are copied from your own filaments
  of that material. Own none of that material and nothing is created; the console says which
  material to add one of first.
- New command behind the lane's **update spool data** button,
  `SH_APPLY_TAG_TO_SPOOL CHANNEL={0..3} SPOOL=<id>`: writes what the lane's tag says
  onto a spool you picked and binds the tag to it, so a spool you already have in Spoolman takes the
  tag without you retyping anything. The lane moves onto that spool there and then, and a reel that
  another spool already owns is refused with the lane left exactly as it was.
- New command behind the lane's **add spool** button, `SH_ADD_SPOOL_FROM_TAG CHANNEL=<lane>`: makes a new Spoolman spool out of the lane's
  tag when you ask for it. A lane whose tag matched something loosely, or that you skipped at the
  time, could only be sorted out in Spoolman by hand. The new spool carries the brand, material,
  colour and article number off the tag, and the tag is bound to it so the same reel is recognised on
  its own next time.
- New setting, **Make a spool out of a tag Spoolman does not have**, on by default: creating a spool
  and writing a card onto one both happen on their own. Turn it off and a tag Spoolman does not have
  is only reported, nothing is created and nothing is written. Asking for either by hand works
  whatever the setting says.
- The lane card in the AFC panel now says exactly what the printer already tells the slicer that lane
  is loaded with, "SUNLU PETG Basic": brand, material, sub-type. It is the same name you read on the
  slot in Snapmaker Orca's **Device** tab and name your preset after, so the panel, the slicer and
  Spoolman stop disagreeing, and everything you already use to control that name controls the card
  too. It is there the moment the spool is added, where the card used to show only the sub-type,
  "Matte" on its own, until something else refreshed the lane.
- A Spoolman that never answers now says so, on the console, and says to check it is running. Before,
  the lane went quiet with no message anywhere and looked exactly like a tag nothing matched, which
  sent you hunting for a spool that was already there.

## 0.1.34

- The **Show my hand-picked spools in Snapmaker Orca** setting is removed. A spool you pick yourself
  is now always announced under its real brand; nothing is renamed to `Generic` any more. Tagged
  spools never went through this: what the tag says wins.
- To see a hand-picked spool in Snapmaker Orca, name a filament preset exactly what the printer
  reports, capitals included. It matches against every preset, the ones it ships and the ones you
  made yourself; the earlier notes said built-ins only, which was wrong. No match means the spool is
  listed nowhere, with no error. The name the printer filed is shown on the slot in Snorca's
  **Device** tab, so you can copy it from there. Plain OrcaSlicer matches differently, and how it
  should behave is being worked out with one of its developers.
- Spoolman has no sub-type field, so the printer now looks in three places for one: a `sub_type`
  field you added in Spoolman, the `variant` field the extended firmware writes there, or the
  filament name itself. A SUNLU PETG named just `White` with `Variant` set to `Basic` is announced
  as `SUNLU PETG Basic`.
- Reading it from the name means a sub-type word anywhere in the name, in any capitals:
  `RAPID PETG Blue` gives `Rapid`. A Shore hardness counts too, at any value, so `TPU 82a Black`
  gives `82A` and `Hard TPU 63D` gives `63D`. With nothing found anywhere, the sub-type is `Basic`,
  the way Snapmaker names its own base line and the way a tag with no sub-type already reads, so a
  spool with nothing filed is announced as `SUNLU TPU Basic`.
- New setting, **Where the sub-type comes from**: the order those three are tried in,
  `sub_type,variant,name_inferred` by default, first one with a value wins. Reorder it if `variant`
  should beat a `sub_type` you set yourself, or remove `name_inferred` to stop the name being read.
- New setting, **Spoolman pick overrides a tagged lane**, off by default: who wins when a lane has
  both an RFID tag and a spool picked in Spoolman. Off, the tag wins, which is what happened before.
  On, Spoolman wins. Coming from the extended firmware, where your spool profiles live in Spoolman:
  turn this on, or a tagged lane goes by what is written on the tag and your Spoolman profile is
  ignored. On is new ground: the printer may still refuse to change a tagged lane.
- A spool already picked keeps the name it was filed under until you pick it again.
- Fix: a spool whose tag carries a short article number is no longer tracked against somebody
  else's filament. Before, a tag reading `2` could pick up a filament numbered `34062` and draw
  that roll's weight and length down instead of the one on the printer. A filament is now used only
  when its article number is exactly the one on the tag and only one filament has it; anything else
  leaves the spool untracked rather than bound to the wrong roll, and the console says what it read
  and how many filaments matched.
- Fix: a lane holding a spool the printer cannot identify no longer shows the roll that was there
  before. Before, an untracked spool sat on the AFC panel under the last roll's brand and name, and
  clearing it changed nothing there.
- Fix: "clear all spools" now empties the AFC panel too. It cleared Spoolman and the printer, but
  every lane on the AFC panel kept showing the roll that was in it. Taking a spool off a lane was
  never affected. Both fixes need the AFC Lite plugin 0.1.11 or newer for the panel to follow: on an
  older one it keeps showing the old roll.

## 0.1.33

- Fix: a spool you pick yourself now shows up in Snapmaker Orca. Before, only tagged spools did:
  a hand-picked one was sent to the slicer under its real brand, which Orca lists nowhere, so
  **Machine Filament** came up empty for it. The printer now reports it as `Generic` plus its
  material, the only name Orca can match. Your spool in Spoolman and the lane name on the AFC panel
  keep the real brand.
- New setting, **Show my hand-picked spools in Snapmaker Orca**, on by default. Turn it off and the
  brand recorded in Spoolman is sent to the slicer again, with Orca back to listing nothing for
  anything but Snapmaker spools.

## 0.1.32

- A Spoolman published over https, or behind a name on the standard web port, can now be used: the
  server address is taken whole, protocol and all, and written to Moonraker exactly as you typed it.
  Typing just a host and port asks you which protocol to use. Addresses already saved keep working
  unchanged.

## 0.1.31

- Fix: a tag bound by another app that writes the same `card_uids` field now resolves here however
  that app spelled the UID: any letter case, `:` or `-` between the bytes, the bytes spaced apart, a
  leading `0x`, a list or one comma-separated value. Every spelling is read as the one tag it is, so
  the same physical tag no longer reads as two different tags and binding it again adds no duplicate.
  A UID we write back is always stored bare and lowercase, whatever it looked like before.
- New setting, **How tag UIDs are stored in Spoolman**: `array` (the default, a proper list) or
  `comma_separated`, for when another app reading this field cannot handle a list. Either form is
  read back correctly here, so the choice only affects what other readers see.

## 0.1.30

- Every lane line now also prints the card's own UID, in hex, next to the spool it resolved to, so you
  can read the UID straight off the console and bind it with
  `SH_BIND_CARD_UID CHANNEL={0..3} SPOOL=<id>` instead of digging it out of the firmware. A lane whose
  tag has no usable UID (none at all, or one that changes on every tap) says nothing extra, because
  there is nothing there to bind.
- Doc: the page now records what was checked on a real printer (Snapmaker U1 on stock firmware, two
  genuine Snapmaker spools: binding the card UID makes the lane resolve by the card, with the Article
  Number cleared so no SKU match was possible), and adds a "Limits worth knowing about" section
  covering the slicer's own sync behaviour and what to do about a tag Spoolman knows nothing about.

## 0.1.29

- Fix: a manual tool change while the printer is idle no longer prints a phantom "Cannot resolve
  extruder for T{n}" error. The tool-to-extruder map had two sources of truth: the tracker read
  the live firmware map (always current), while the tool lookup read a separate cached copy that
  was only filled during a print and wiped when a print ended. Outside a print (and permanently in
  manual mode) the cache was empty, so the lookup failed and logged the error even though the
  tracker resolved the same tool fine. The cache is gone; both now read the one live map.
- Internal: removed the unused print-resume handler that only refreshed that cache.

## 0.1.28

- Internal: the helper coordinator was decomposed into one-concern modules (options parsing,
  holder state, resolution, detection/sync, manual-pick restore, DUMP report); no behavior
  change. U1-specific facts (tooling constants, print-task reads, AFC lane access) are
  consolidated behind the device modules, groundwork for a future mainline-Klipper submission.

## 0.1.27

- Fix: manual-spool restore actually restores. 0.1.26's restore checked filament presence at
  klippy-ready, when the firmware's filament_exist still holds its all-False defaults, so every
  pick was deleted as "filament gone". Presence is no longer checked at restore (a genuinely
  pulled filament is released by the removal watcher once the firmware reports it); only a tag
  that appeared while powered off supersedes a saved pick.
- Fix: a tagged spool whose SPOOL_ID arrives as a string no longer logs as "Spoolman spool N":
  the label cache lookup tolerates both key types.

## 0.1.26

- Add: manually picked spools survive restarts and reboots. Picks persist to
  `manual_spools.json` beside `rfid_data.json` (written atomically on every change) and are
  replayed at klippy-ready through the normal pick cascade, so the screen, AFC lane label,
  Spoolman widget and location all come back on their own. A tag that appeared on the lane
  while powered off wins; a lane whose filament left while powered off is released instead.
- Fix: a manually picked spool now logs like a tagged one ("Vendor Material Name (colour: ...,
  Spoolman id: N, sku: ...)") instead of "Tracking: Spoolman spool N" -- the spool data the pick
  already fetches for the screen write doubles as label data.

## 0.1.25

- Fix (review find): every explicit active-spool clear (print end, cancel, CLEAR_ALL_SPOOLS,
  SH_CLEAR_ACTIVE_SPOOL) now goes through the tracking owner instead of straight to Moonraker.
  A bypass left the tracker's ground truth stale, so the NEXT print starting with the same tool
  was equal-skipped: no consumption tracked until its first toolchange. Also: a tool still
  mounted when a print ends is no longer re-applied (a finished print consumes nothing), and
  the orphaned direct-clear helper was removed.

## 0.1.24

- Fix: no more "Tracking: no active spool" in the middle of an idle toolchange (the 57 -> none
  -> 57 flap). The park->pick gap is transient regardless of print state; a carrier-empty now
  clears the active spool only when it PERSISTS past a 5-second settle window (a real eject).
  Print end/cancel and pulling the last spool still clear immediately: those are settled facts.
  Exactly one Tracking line per toolchange, at macro time.

## 0.1.23

- Add: Fluidd's AFC card shows filament names OUT OF THE BOX. Fluidd 1.37.2 ships the card's
  name row hidden behind a UI option (uiSettings.afc.showFilamentName, default off); a new tiny
  Moonraker component (afc_ui_defaults) seeds that option ON once, in Moonraker's database,
  where Fluidd persists it anyway. No bundle patching, and only when the key is absent: turning
  the row off in the UI afterwards is final.

## 0.1.22

- Fix: every RESOLVED lane now gets its Spoolman display name pushed to the AFC panel
  (SET_LANE_FILAMENT_NAME), not just manual picks. An RFID-detected lane previously showed no
  filament name in the panel: the panel only displays a name the helper pushed, and the tag
  resolve path never pushed one.

## 0.1.21

- Fix: the toolchange macro trigger applies IMMEDIATELY again, restoring the original
  semantics: SET_ACTIVE_SPOOL is the first line of every T-macro, so the active spool lands
  slightly BEFORE physical pickup and the prime-tower purge is attributed to the incoming
  filament. (An earlier guard deferred the macro to the park-detector signal, which pushed the
  switch seconds past pickup; re-probed with verbose logs, the park sequence does NOT invoke the
  T0 macro on the current firmware, so the deferral protected against nothing. If a spurious
  macro claim ever does happen, the detector recompute corrects it within one sample.)
- Fix: the carrier watcher samples at 4 Hz instead of 1 Hz (a sample is a handful of in-process
  attribute reads), tightening eject/settle and panel-pick reaction times.

## 0.1.20

- Add: a spool chosen in the AFC panel's own spool-selection dialog now flows everywhere. The
  panel's SET_SPOOL_ID lands on a lane attribute nothing else reads; the carrier watcher picks
  it up and routes it onto the lane's home tool, so the ONE existing pick cascade runs: printer
  screen (color/material), Spoolman widget, location stamp, active-spool recompute. A lane with
  an RFID-identified spool is left alone (the tag stays the source of truth), and the echo of
  the helper's own push-back to AFC is recognised and never loops.

## 0.1.19

- Architecture: spool tracking is BACK IN THE HELPER, whole. Over several iterations the
  Moonraker `print_task_bridge` component had quietly grown from its original narrow job (mirror
  a manual pick's color/material onto the screen) into a parallel reimplementation of the
  helper's core duty: it owned the active spool, the virtual-tool resolution, location tracking,
  and faked the helper's "SH [INFO]" console voice by remotely running `RESPOND` gcodes (each
  line printed twice: command echo + output). The bridge is DELETED. Everything it did now runs
  inside the Klipper-side helper, in-process: screen/lane writes (`print_task_writer`), the
  active-spool rule (`active_spool`), pick/mount/removal detection (`carrier_watch`, a 1s
  reactor poll: no gcode interception, no cross-process races), and the coordinator
  (`tracking`). All console output goes through the helper's own Logs library again
  ("Tracking: ..."), and the toolchange macros call SET_ACTIVE_SPOOL again: the macro trigger
  and the carrier recompute feed ONE idempotent apply, so they cannot fight (the race that
  originally justified the takeover is structurally gone). Everything device-verified is
  retained: home-tool-wins virtual tooling, mid-print write deferral, official-channel guard,
  park-gap suppression, location stamping, UNKNOWN labels, colour naming, manual-pick lane
  labels. Only `spoolman_proxy` (dumb HTTP transport) remains Moonraker-side.

## 0.1.17

- Fix: UID binding (`SH_BIND_CARD_UID` and auto-register) never actually reached Spoolman -- the
  server rejected every write with 400. Spoolman validates a text extra field's VALUE the same
  way as its default (`json.loads` of it must be a string), and the value was sent as a bare
  JSON array. The value is now JSON-encoded twice like the field default, and the read side
  understands that wire form (plus every legacy form) so a binding written by the mobile
  companion app reads back correctly. This path had been broken since the feature was born.
- Fix: `SH_DEBUG SKU=...` raised a TypeError before sending any request -- `lookup_spoolman` had
  grown an unused middle parameter while its command-layer caller kept the original two-argument
  call. Broken since the repo's first commit; the command layer now has its own regression
  tests driving the real resolver.
- Fix: no more transient "Active spool -> none" on every mid-print toolchange. The carrier
  necessarily passes through an unmounted instant between parking one tool and mounting the
  next; nothing extrudes while parked, so that blip was pure churn (a misleading console line
  and an extra Spoolman call per toolchange). A mid-print carrier-empty is no longer pushed;
  a settled carrier-empty (eject, unload, print end) still clears the active spool immediately.
- Change: UID auto-register is now off by default at every layer (the config default already
  was; the internal default matched it). Explicit `SH_BIND_CARD_UID` is unaffected.

## 0.1.16

- Add: every active-spool change (set or clear) is now announced in the Fluidd/Mainsail console
  (`RESPOND MSG="Active spool -> ..."`, matching the existing "SH [INFO]" style the RFID relay
  uses), not just tracked in the daemon's own log. Consumption tracking that only shows up in a
  server-side log file is invisible day-to-day and easy to distrust even when it is working
  correctly; this makes every toolchange's tracking decision visible where the user is actually
  looking.

## 0.1.15

- Fix: 0.1.14's tie-break ("exactly one distinct real spool among claimants, else unknown") was
  still wrong for Snapmaker's own "virtual tooling" (a print's `map_table` option routes its own
  T0/T1 onto whichever physical extruders are actually populated, e.g. `map_table=[[0,2],[1,3]]`
  when only 2 of 4 lanes are in use). Device-confirmed on `unU1jr` running exactly that: E2's
  tracking happened to work (its only borrower, T0, had no spool of its own), but E3 did not --
  its borrower, T1, carries spool 24, which is T1's own STALE identity from T1's native channel
  (1), nothing to do with what is actually on E3. 0.1.14 treated that stale value as a second,
  differing claim and gave up as "ambiguous". Root fix: a physical extruder's OWN tool index
  (tool N's native extruder is N -- how DETECT_SPOOLS populates it before any print-specific
  remap) is that channel's ground truth and now always wins outright when it has a resolved
  spool; a borrowed tool's spool_id is only even considered when the home tool itself has never
  resolved one.

## 0.1.14

- Fix: `resolve_active_spool` picked the FIRST logical tool mapped to the physical extruder in
  `AFC.current_lane`, with no way to tell an unclaimed tie-mate from the one actually carrying
  the physically mounted spool. Device-confirmed on `unU1jr` with a purposely remapped table
  (T0 and T1 both pointed at the same physical extruder as T3): the carrier had a real,
  RFID-tagged red spool on that extruder, but T0 -- the first claimant, with no spool of its own
  -- won every time, so Spoolman tracked nothing. Now every claimant of a physical extruder is
  considered (`tools_for_physical_extruder`), and only the DISTINCT non-empty spools among them
  count: exactly one is unambiguous and wins even past empty tie-mates; two or more claimants
  disagreeing on a real, different spool is genuinely unresolvable from `current_lane` +
  `spool_id` alone, so that case now resolves to no active spool rather than silently guessing
  and risking a wrong material getting credited for the consumption.

## 0.1.13

- Fix: 0.1.12's active-spool recompute (`_reconcile_active_spool`) skipped itself entirely while
  a print was `printing` or `paused`, so a toolchange mid-print never updated the active spool at
  all -- Spoolman stopped tracking consumption for the whole rest of the print the moment it
  started, recovering only once the print ended. Device-confirmed on `unU1jr`: dry-dock tool
  selects tracked correctly, but the active spool went stale within seconds of a print start and
  stayed that way for the print's whole duration. Root cause: this recompute was written to mirror
  the (correct) deferral used for the `print_task_config` firmware color/material write, but that
  deferral exists only because writing firmware config mid-print can race the hardware's own RFID
  re-read (see 0.1.12's `_should_write_filament_config` fix). Setting the active spool is just a
  Spoolman webhook call with no such race, so it never needed to wait -- it now recomputes on every
  status update regardless of print state, matching the whole point of tracking consumption in the
  first place: while the print is actually running.

## 0.1.12

- Fix: auto-binding a tag UID on SKU match (`card_uids_auto_register`) always failed
  (`Bind failed for spool <id>: HTTP 400`) for every official/SKU-tracked spool (e.g. genuine
  Snapmaker filament). The startup call that defines the `card_uids` Spoolman field
  (`define_card_uids_field`) was itself silently rejected by Spoolman ("Default value is not valid:
  Value is not a string"): a `text` field's `default_value` must decode to a string, but the
  empty-list default was only JSON-encoded once (`"[]"`, which decodes to a list). It is now encoded
  twice so it decodes to the string `"[]"`, matching how every other text-field default (e.g. the
  built-in `nfc_id` field) is shaped. Device-confirmed against a live Spoolman instance.
- Redesign: the active spool is now governed by exactly three rules -- a mounted tool's resolved
  filament is the active spool; no tool on the carrier means no active spool; no spool loaded
  anywhere also means no active spool -- computed by ONE pure, idempotent recompute
  (`resolve_active_spool`, from AFC's `current_lane` plus every tool's last-seen `spool_id`) run
  after every status update that could move either input. This replaces an earlier design where
  "set on mount" and "clear on unmount" were two separately edge-triggered mechanisms, one of them
  a Klipper-side toolchange macro (`base_tools.cfg`'s `SET_ACTIVE_SPOOL` call, now removed) entirely
  independent of this bridge. The two could each miss the other's update, producing a chain of
  symptoms as each was patched in isolation: a `DETECT_SPOOLS` resync (which touches every lane's
  `spool_id` as routine housekeeping, not a pick you made) could promote an unmounted lane to
  active; a carrier going back to empty could leave the previous tool's spool stuck active; and
  -- the final and most direct regression -- switching from one mounted tool to another could
  strand the active spool empty entirely, because the new tool's spool_id does not necessarily
  CHANGE at the mount instant (DETECT_SPOOLS may have resolved it long before), so nothing
  re-triggered a "set" once a reliable "clear" was added. Recomputing from current state instead of
  reacting to whichever edge fired closes all of these at once: the result is the same regardless of
  which input (the mount or the spool_id) the printer happens to report first or last. A printer
  without afc-lite (no carrier-mount concept reported at all) is unaffected: every pick stays
  eligible, matching a single-extruder printer where "selected" and "mounted" are the same thing.
  Skipped (not deferred) mid-print, caught up via the existing pending-pick drain when the print ends.
- Fix: `DETECT_SPOOLS` could trip the firmware's own `[print_task_config] filament_config, official
filament, not configurable!` exception (Klipper exception id 522), which the touchscreen surfaces
  as a scary "System Anomaly" popup -- not a real hardware fault. Root cause: a time-of-check/
  time-of-use race. `DETECT_SPOOLS` kicks off a fresh hardware RFID re-read of the SAME channel it
  is also resolving against Spoolman; the bridge decided a channel was safe to write into using its
  subscription cache (`self.print_task`), which can be stale by up to a poll interval, then queued
  the write -- but by the time that queued write actually reached Klipper, the firmware's own
  RFID re-read had already flipped the channel "official" in the meantime, and the unguarded write
  was rejected. The bridge now re-checks with a FRESH, uncached query immediately before every
  firmware-mutating write, closing the race down to the (much smaller) gap between that query and
  the write landing. Device-confirmed: the exact gcode line Klipper rejected
  (`SET_PRINT_FILAMENT_CONFIG CONFIG_EXTRUDER=0 VENDOR="eSun" ...`, no `FORCE`) matched the bridge's
  own `_apply_spool` output byte-for-byte in the printer's `klippy.log`. Also hardened as defense in
  depth: `_run_gcode` no longer lets a klippy-side command rejection raise and abort the rest of
  that tick's reconciliation (other tools, the lane-name push) -- it is caught (via klippy_apis'
  `default` parameter), logged, and the rest of the batch proceeds.

## 0.1.11

- Optional spool-location tracking: turn on "Track spool location in Spoolman" and every spool
  loaded on the printer gets this printer's name written to its Spoolman `location` field (cleared
  when the spool is unloaded), so the Spoolman inventory shows which printer a spool is on. Opt-in
  (off by default). The location name auto-defaults to this printer's own display name (the instance
  name from the frontend, read from Moonraker's database), so it needs no config; set the name field
  to override. Works for every loaded lane (tagged and manually picked), driven by the bridge which
  already sees every tool spool_id change.
- A manually picked spool on an untagged lane is now RELEASED when its filament is physically pulled.
  Such a lane fires no RFID event on removal, so its tool spool_id (and therefore its Spoolman
  location, the screen slot, and the AFC lane name) used to stay stale -- just like fluidd/mainsail.
  The bridge now watches the firmware's `filament_exist` flag and clears the lane's spool_id when its
  filament leaves, cascading through the usual cleanup. Skipped mid-print (a runout is the firmware's
  to handle).

- Identify a spool by its tag's hardware UID, not just its decoded SKU or an explicit spool id.
  Every NTAG (and any keyless proprietary tag the reader surfaces by UID) can be bound to a
  Spoolman spool through a `card_uids` extra field, so even tags we can't fully decode are tracked
  once bound. The field name is `card_uids` on purpose: it is the same field a companion mobile app
  writes, and we read what that app stores however it spelled it, so a binding made there resolves
  here (see 0.1.31). The reverse is not guaranteed: our value is a JSON array inside the JSON string
  Spoolman requires of a text field, which a reader that only splits on commas does not decode, and
  0.1.31 adds a setting for that reader. A spool has two sides / two tags, so
  `card_uids` is a LIST of UIDs; binding appends a UID only if it is not already assigned to any
  spool (no duplicates), and a lookup that hits more than one spool takes the first. A configurable
  resolution order (`card_uids_strategy`, default `spool_id,uid,sku`, first match wins) picks which
  identity wins, and `card_uids_auto_register` (opt-in, OFF by default) adds the current UID to a
  spool the moment it is resolved by SKU, so the next tap is a direct UID match; with it off, tags
  are only ever bound on explicit request (`SH_BIND_CARD_UID`). Binds use GET-merge-PATCH so a
  spool's other extra fields (and its other tag UIDs) are preserved. Re-randomized (DESFire) UIDs
  are never used as a key.
- New `SH_BIND_CARD_UID CHANNEL=<n> SPOOL=<id>` g-code command to bind a channel's current tag UID
  to a spool by hand (recovers from any miss; also what an app-side bind affordance would drive
  later). The `card_uids` Spoolman field is defined automatically on startup.
- Picking a spool for a lane (its tool `spool_id` set to a real id, e.g. from the Spoolman panel)
  now makes it Spoolman's active spool, so tracking activates even when that tool is not mounted on
  the carrier. The active spool follows the SELECTED spool, not the carrier-mount: the previous
  "no tool mounted -> clear" rule (which wrongly wiped a loaded-but-unmounted selection) is gone. An
  unknown lane (no `spool_id`) is never in the active-spool path; pulling the last spool off the
  machine still clears it.
- `DUMP_SPOOLS` is now honest and readable: each line is labelled by tool (`T0:`..`T3:`), an empty
  lane reads `empty` (instead of an inconsistent `UNKNOWN`/`Missing Filament Info`), and a
  hand-assigned spool reads `Spoolman spool <id> (manually assigned): <vendor> <filament name>`
  (e.g. `ELEGOO Matte Teal Green`) instead of `UNKNOWN`. The bridge now always pushes the lane's
  vendor+name label on a pick (not only when the print_task_config write changes), so a re-pick
  after a restart re-labels the lane.
- An empty lane is no longer mislabelled `loaded with UNKNOWN filament` during `DETECT_SPOOLS` (the
  detector re-reads every channel, and a bare lane reports untagged just like a real loaded-untagged
  one). The firmware's `filament_exist` flag now distinguishes the two, so only a lane that actually
  holds filament is reported/held as UNKNOWN; a bare lane stays empty.

## 0.1.10

- Fix: a picked spool stopped reflecting to the screen/AFC after a Klipper restart. The bridge
  subscribed to spool-id changes only once, but Moonraker drops every subscription callback on a
  Klipper disconnect, so after the first `firmware_restart` the bridge went deaf. It now
  re-subscribes on every `klippy_ready` and reconciles the current spools on (re)start, so a spool
  set before the restart is re-applied.
- Clearing a lane now mirrors too: when a non-tagged lane's spool is removed, the bridge resets
  that slot to the firmware's empty defaults and blanks the AFC lane name (it used to leave the
  removed spool's color/material on the screen).
- `CLEAR_ALL_SPOOLS` now clears every lane, including RFID-tagged/"official" ones (it issues the
  firmware's `FORCE=1` reset that those lanes require) and pushes the clear to AFC. It also no
  longer spams an error for every non-existent tool macro (tools with no `spool_id` are skipped).
- Spoolman's active spool is now cleared when the last spool is pulled off the machine (every
  tool's spool_id is gone) and no print is running, instead of only at print end. (See 0.1.11 for
  the active spool also following a manual pick.)
- A loaded-but-unassigned spool (untagged, no Spoolman spool picked) now reads just "UNKNOWN" in
  the helper's logs/labels instead of "NONE" -- present but unidentified, not absent -- and drops
  the meaningless firmware-default colour/spool-id/sku it used to carry. This is only our own
  labelling; the firmware's print_task_config keeps "NONE" (its sentinel for "not edited", which
  drives the runout / sensor / flow-calibration prompts), so SM behaviour is untouched.
- Filament colours in the helper logs now read as "#RRGGBB (name)" (e.g. "#1D6C6A (teal)") instead
  of a raw ARGB integer like "#4294967295".

## 0.1.9

- When mirroring an untagged spool, the bridge now also pushes a composed `"<vendor> <name>"`
  label ("ZIRO Silk Gold") to the AFC lane via `SET_LANE_FILAMENT_NAME`, alongside the existing
  color/material write. The AFC panel cannot compose vendor+name itself (it shows the Spoolman
  filament name alone), so this gives an untagged channel the richer label; RFID-tagged channels
  stay untouched.

## 0.1.8

- Fix: the color/material write was rejected by the firmware ("incomplete parameters").
  `SET_PRINT_FILAMENT_CONFIG` requires the vendor and sub-type whenever a material is set, so
  the bridge now always sends them together (Spoolman has no sub-type, so it is left empty).

## 0.1.7

- Untagged spool color and material now reach the printer touchscreen and the AFC panel.
  When you pick a Spoolman spool for a lane that has no RFID tag, a passive Moonraker
  observer writes that spool's color, material, and vendor into the printer's print task,
  so every view agrees without touching the screen. RFID-tagged lanes are left alone
  (the tag stays the source of truth). A pick made mid-print is applied when the print ends.

## 0.1.6

- Manual Spoolman spool selection reflects on AFC: when a tool's spool id is set
  by hand (no RFID), the per-tool sync pushes it to the matching AFC lane so the
  panel shows the filament name.

## 0.1.2

- Selection **mode** (auto/manual) and **log level** are now configurable from the plugin
  detail page, and can be changed on an installed printer without a reinstall.

## 0.1.1

- Internal cleanup of the Klipper module (clearer structure, full test coverage). No change
  in behaviour.

## 0.1.0

- First release: syncs the active spool to your Spoolman server, with optional RFID
  auto-detection via the RFID Spool Reader. Handles the U1's 32 virtual-tool system.
