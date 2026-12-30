# MetalFab software: plan

Draft, 2026-12-27.

**Built the same evening:** steps 1 and 2, the "part fits between old cuts" half of step 5, and from the "later" list: automatic nesting and text.
The app is `SheetCut.cmd` on Windows, or `app/server.py` on Linux; see `docs/user-guide.md`. It has a pretend cutter for practice.
**Added later that evening:** the laser path and lead-ins drawn over the drawing, cloned layers (since 2026-12-28 with their shapes, on a right-click), locked materials, and use from other PCs on the network.
**Added after LightBurn's:** an MCP server, so an AI assistant can work on the open drawing. It has no tool for the cutter or the sheets, and must not get one.
**Built 2026-12-28:** steps 3 to 6 below: connect, load, snapshots, sheets, history and test pieces.
**Tried on the real cutter the same day:** steps 3 to 5, on 22ga steel. The results are in [shop-test.md](shop-test.md). 18ga steel on air and 16ga steel on oxygen were tuned on 2026-12-29, and 14ga and 11ga steel on oxygen on 2026-12-30. Their test pieces were drawn by hand, so the built-in test-piece sets of step 6 still haven't been tried.

## To do

**Words:** a **snapshot** comes from the cutter's own cameras: the **bed snapshot** is the app's background, the **close-up snapshot** is one patch.
A **picture** is an image file you bring in yourself, such as artwork to trace.

Added 2026-12-27, roughly in the order to do them.

**Bugs: fixed 2026-12-28**

- [x] **Fit on stock could place a part over an existing hole,** if that hole was cut with tabs, overcut, or a curved lead-in of 2 mm or more. The job check's warning missed them too.
- [x] **Mirrored DXF ellipses, splines and old-style polylines** came in at the wrong place.
- [x] **A chosen start point moved** when a rectangle was resized.

**Camera and machine: built 2026-12-28, tried on the real cutter the same day**

- [x] **New snapshot button.** Raises the head, parks it at the back, takes two photos under different lights as Studio does, flattens them with the
  cutter's own calibration and swaps the background.
- [x] **Live camera view.** Repeated stills of the whole bed or the close-up, about 0.8 a second. Whether the `media_stream` channel carries video is still unknown:
  run `tools/metalfab_stream.py` at the shop.
- [x] **Jog the head from the app.** Steps of 1 to 50 mm at 1500 mm/min, always head up first, only when the cutter is resting with its lid closed.
- [x] **Connect and Load.** Status, live air pressure, Load and Cancel. Load stays off while the air is over 5 PSI out, the lid is open or the height sensor isn't calibrated. The cut still starts with the button on the machine.
- [x] **Record of real cuts.** Each one goes on the sheet's map with its file, settings, air reading and result, and you add a note. A cut that was stopped partway counts as all cut.
- [x] **More than one sheet.** Start a new one. Lining up on two points was removed on 2026-12-28: if a sheet moves, its holes are found again instead.

**Who may use the cutter (changed 2026-12-28):** anyone on the network, from a PC or a phone, with no login and no pairing. Only the button on the machine starts a cut.

**The phone: built 2026-12-28, not tried on the real cutter yet**

- [x] **A page for the phone at the machine.** It jogs, homes, calibrates, loads, pauses and cancels. See the [phone guide](phone.md).
- [x] **The phone and the PC both in control at any time,** on the job that's open on the PC. MetalFab or Emulated is picked on the PC, and the phone follows.
- [x] **Connects by itself,** and tries again every 10 seconds.
- [x] **Emulated works like the real cutter,** in real time and with the same buttons as MetalFab. Its practice options were taken out.
- [ ] **Try it at the machine.** The list is at the end of [shop-test.md](shop-test.md).

- [x] **Calibrate the height sensor.** Without it the cutter stops at the first cut with error E104 and still reports the job as finished. A job that ends that way isn't recorded as cut.
- [x] **Take a waiting job off when the browser is closed.** A refresh keeps it, and a running cut carries on.
- [x] **Start with a blank sheet.** A new copy no longer shows the first shop's sheet.
- [x] **Drag whole edges of the sheet outline,** and look for holes even when the sheet's edges aren't found.
- [x] **Keep out and Already cut layers.** Keep out areas stay when a job is opened, and parts stay when the holes are found again.

### At the machine

[shop-test.md](shop-test.md) was worked through on 2026-12-28, with overcut, tabs and canceling in the middle of a cut added later that day. Skipped, so still untested: closing the program itself with a job waiting, and losing the network during a cut.

- [ ] **Test slow start on thicker metal.** It hasn't been cut yet. Pierce has: on oxygen, in 16ga on 2026-12-29 and 14ga and 11ga on 2026-12-30.
- [x] **Corner power** (built and cut on metal 2026-12-29, 16ga steel on oxygen at 60 mm/s). 60 % left the least dross at the corners and slots, 40 % also cut through, and 25 % left the corners and slots joined.
- [ ] **Fine-tune the bed photo correction.** Seen at the machine on 2026-12-28: it works well but is still a little off. The fit left about 0.3 mm on average, 0.8 mm at worst,
  and only used holes at X 276 to 608, Y 210 to 503. Holes over the rest of the bed would improve it. The values are in `jobs/camera.json`.
- [x] **Work on finding the holes in the sheet.** Used all day on 2026-12-28, and good enough. Holes in the lights' reflection can still be missed.

**Tutorial: first version built 2026-12-28, to be redone later**

- [ ] **Make the tutorial work on the real screen.** Today **Help > Cut your first part** teaches with a BOB tag on a clean sheet, with most of the screen dimmed. The
  approach and the animation are right, but it's too elementary. It should do the work on the same full screen, with the same tools, that you use for real jobs.
- [x] **What comes loose:** after a practice cut, or from the View menu, shows which pieces are cut free and which are held by tabs.

**Better cuts**

- [x] **Test-piece sets** (step 6, built 2026-12-28, not cut yet). **Test > Test pieces** varies speed, power, height, focus or air. A locked material
  is copied first. **Work out the kerf** turns caliper sizes into a kerf.
- [x] **Jogs that avoid tip-ups** (built and cut on metal 2026-12-28: the head went round the loose pieces and nothing tipped). A jog goes round pieces that are already loose, the order prefers a cut
  that can be reached without crossing one, and a cut may start on another corner or side so its end faces the next one. Where there is no way
  round, the job says "Check first" and the jog is red. Pieces under 6 mm are ignored, since they drop between the slats. The files still have no lift
  between cuts. Studio's estimator has a "leapfrog" lift turned on, but whether the machine lifts by itself is unknown; watch for it at the shop.
- [x] **Curved lead-in and lead-out** (built and cut on metal 2026-12-28). On 22ga steel the straight 1 mm lead-in was cleaner than a curved 3 mm one, and a 1.5 mm lead-out made no difference. So both stay off by default.
- [x] **More warnings** (built 2026-12-28): loose pieces that could tip up, metal under 1 mm between cuts, and detail too fine to get near the set speed.
  They are notes, not "Check first", because ordinary jobs have them. The 48 mm between slats was read off the bed snapshot.
- [x] **Slow start and pierce settings** (built 2026-12-28, not tried on metal). Under Cut settings. They belong to the material, so a locked one keeps its own.
- [x] **Shared cut lines** (built and cut on metal 2026-12-28: four 25 mm squares, whole, clean and within 0.05 mm). Straight sides drawn exactly one kerf apart are cut once. The first part is cut all
  the way round; its neighbors start and end in that slot. Not with tabs.
- [x] **Find the holes in the sheet from the snapshot** (built 2026-12-28, rewritten the same day after its first real photo). Brightness alone can't tell: slats and the shiny tray show through
  the holes, as bright as the sheet. The user sets the outline, and sharp edges and changes of color inside it mark the holes. Holes in the lights' reflection are still missed.

**Drawing**

- [x] Text along any path (built 2026-12-28).
- [x] Variable text, such as serial numbers (built 2026-12-28).
- [x] Open `.lbrn`, `.ai` and `.pdf` files (built 2026-12-28). The LightBurn reader was tried on 23 real projects and the PDF reader on 17 real files. The one
  for old Illustrator files has only seen a made-up sample.
- [x] **A Sheet layer for the sheet's outline** (built 2026-12-30). Dark blue, never cut, and locked. Unlock it to change the outline; every change is kept as you go.
- [ ] **Different symbols for corner and smooth points.** In Edit points every point is a square, so you can't tell which kind it is until you move a handle.
  Use Inkscape's shapes: a diamond for a corner, a square for a smooth point.

**Later, in another session: image processing**

- [ ] **An easy way to delete a layer.** Asked for on 2026-12-30. The only button is at the bottom of Cut settings, inside More settings, where it's hard to find. Put it in the layer list too.
- [x] **Show the laser's position on the bed picture.** Done on 2026-12-30: a red dot in a white ring, hidden during a cut.
- [x] **Keep the calibration mark on the bed picture.** Done on 2026-12-30: a yellow plus on both screens, wherever it was done from, until another sheet goes on. It isn't on the Guides layer any more.
- [ ] **List the cuts under the Already cut layer.** Asked for on 2026-12-30. The layer opens and closes in the layer list. Open, it shows every cut as it gets done. Clicking a cut in the list highlights and selects it on the bed,
  and it can be deleted from there. Today a cut can only be picked on the bed itself.
- [ ] **Open and close the gas valve from the phone.** Asked for on 2026-12-30. A full-width button under the arrows was tried and taken out: it upset the layout. Agree on the spot first. One idea is to tap the live Air reading, so nothing on the screen moves.
- [ ] **Make the machine side dependable.** Asked for on 2026-12-30, after an afternoon of these. Each one needs a test, so it can't come back:
  - [x] **The button does nothing.** It was the drawer under the bed: open. The cutter takes the job, then only beeps, with no alarm and no reason. SheetCut now reads the drawer, keeps ▶ gray and says why, and says so if a press isn't followed by a start. Seen working on the cutter. What the cutter says is kept in `jobs/cutter-messages.log`.
  - [x] **Two windows send the phone different jobs.** A thick piece was cut with 11ga settings on 2026-12-30: the recipe was changed in one window and the part placed in the other. Every start of SheetCut also opened another window while the old ones came back by themselves. Now only the window opened last works. The others say so and offer to take over, and a restart doesn't open a new one if one comes back.
  - [ ] **"Connected" with no readings.** After the cutter was turned off and on, SheetCut connected before it was ready and stayed stuck on old readings, with the lid shown as open. It now lets go and tries again, which hasn't been tried with another power cycle. Also show readings as old, not live, when they stop coming.
  - [ ] **Check a change to the pages before restarting.** One fix had a wrong name in it and stopped the PC's machine panel while a job was being set up.
- [ ] **Trace bitmap in the menu.** Tracing works, but only by dropping a picture on the bed or through Open drawing. Give it its own menu item,
  show the picture on the bed behind the traced lines, and let it be traced again with other settings.

## Goal

One screen that takes a drawing to a loaded job on the MetalFab cutter, without xTool Studio: open, place, pick the material, check, load.
**You always start the cut with the button on the machine.**

## What already works

All proven on your cutter on 2026-12-27 (details in `docs/characterization.md`).

| Piece | Tool | State |
|---|---|---|
| Read DXF and SVG, make G-code | `metalfab_gcode.py` | 13 parts cut, up to 147 outlines |
| 22ga settings | `22ga` preset | clean on straight sides, a 1/4 in hole and fine detail |
| Check, load, watch, cancel | `metalfab_load.py` | every cut today, plus one load-and-cancel |
| Snapshots from both cameras | `metalfab_snap.py` | works; the head has to be where the camera can see |
| Close-up snapshot in bed mm | `metalfab_overlay.py` | about 0.2 mm on one square |
| Bed snapshot in bed mm | one-off script | good to a few mm at best; not checked properly |

So the app is mostly a screen on top of parts that exist.

## The main screen

- **Middle: the bed.** The latest bed snapshot, straightened, with a mm grid. Your parts are drawn on top in place, and past cuts are greyed.
- **Left: parts.** Open a DXF or SVG, then drag, rotate, scale to a width, or make copies.
- **Right: material.** Pick "22ga steel (0.030in / 0.76mm), air" and the settings fill in. Focus, air pressure and nozzle show as **set by hand**.
- **Bottom: checks and one button, Load.** The button stays off until the checks pass. Beside it: cutter status, live air pressure, Cancel.

### Checks before Load

| Stops you | Warns you |
|---|---|
| Part off the bed, or on top of a past cut | Metal between cuts thinner than a set width |
| Outlines that cross or don't close | Cutouts small enough to tip up |
| Cutter busy or in alarm | Fine detail that will cut well below the set speed |
| Air more than 5 PSI off | Kerf correction or lead-ins that don't fit |
| Studio still connected | Freed part likely to tip on a slat |

Focus, nozzle and a clear sheet are up to you: the app can't see those, and shows what to set.

### Sheets and history

- Each sheet keeps a record of what was cut where, so you can use up the leftovers.
- If the sheet moves, its holes are found again from a new snapshot.
- Each cut is saved with its file, settings and air reading, and a note from you: clean, ridge, dross. That builds your materials list.

## How it would be built

- **Python on this PC, with the screen in your browser.** It reuses today's code and needs nothing new installed: Python, numpy and Pillow are
  already here. A double-click starts it.
- **Anyone on the network can open it, with no login,** unless it's started with `--host 127.0.0.1`. That includes the real cutter, decided 2026-12-28. Only the button on the machine starts a cut.
  It always refuses requests from other websites open in the same browser. Otherwise a web page could try to load a job.
- **One part talks to the cutter:** `app/machine.py`, through the loader and `tools/metalfab_head.py`, each with a fixed list of allowed requests. The screen can't send anything else.
- **Tests run against the fake cutter** we already have. The real one is only used when you say so.

## Settings: what belongs where

- **Material:** speed, power, height, kerf, pierce, slow start, focus, air, nozzle. Once tested on the machine it is locked, and the app can't change or delete it.
  22ga steel with air is locked. To experiment, copy it.
  Names look like "18ga steel (0.047in / 1.19mm), air": gauge, measured thickness, gas.
- **Layer:** the material, plus lead-in, lead-out, overcut, start, tabs and cut side. For different values, clone the layer and move shapes to it.
- **Shape:** cut side and start point only.

## Safety rules

1. No start command, ever, and no `autoStart`. That includes carrying on after a pause, from the PC or the phone.
2. The lid, key, emergency stop and alarms stay with the machine. The app never bypasses or changes them.
3. The Cancel button is not an emergency stop. The guides say so.
4. The app moves the head only when someone clicks for it. Never during a job, with the lid open or in alarm.
5. No firmware changes. If the firmware version isn't 40.70.014.00.ht2, the app warns before loading, because the protocol may have changed.

## Build order

Each step is useful by itself, and you try it before the next one starts.

| | Step | Done when | Uses the cutter? |
|---|---|---|---|
| 1 | **See and place.** Bed view, open a drawing, drag, scale, rotate, copies, pick material, save the G-code | The skull and the coupon come out the same as today's files | No; uses saved snapshots |
| 2 | **Checks.** Everything in the table above that needs only the drawing | Each check catches a drawing made to trip it | No |
| 3 | **Connect.** Status, live air pressure, new snapshots | Matches what the machine shows | Reads and snapshots |
| 4 | **Load.** Checklist, Load, watch, Cancel | One load-and-cancel, then one coupon cut by you | Yes, with your OK each time |
| 5 | **Sheets and history** | A part fits between old cuts on a used sheet | Yes |
| 6 | **Materials.** Built-in test-piece sets, like today's, for new gauges | A second gauge tuned from start to finish | Yes |

Later, if you want them: automatic nesting, shared cut lines, text, power that drops at slow speeds.

## What could go wrong

| Risk | Plan |
|---|---|
| The bed snapshot isn't accurate enough to place parts tightly | Measure it first against today's holes. Keep a margin, and use the close-up camera for tight spots |
| The gantry hides part of the bed | Move it by hand before a snapshot, or combine two |
| A firmware update changes the protocol | Hold off on updates, or repeat the load-and-cancel test after each one |
| A network drop cancels a cut partway | The app keeps trying to pick the job up again. Not tried on the real cutter |
| The real motion limits differ from Studio's time estimate | Treat times and speeds as estimates until measured |

## Decisions for you

1. **Decided: browser screen.**
2. **Is anything missing from step 1** that you use in LightBurn every day?
3. **Which drawing programs** do your files come from? I'd test with real files from each.
