# SheetCut: start here

Draw, place and practise cuts without the MetalFab, then load them onto it. Everything runs on your own PC, or one other PC on your network. **The app never starts a cut: only the button on the machine does.**

**Tried on the real machine on 2026-12-28:** connecting, the cameras, moving the head, calibrating the height sensor, and cutting 22ga steel. What was tried, and what was skipped, is in `docs/shop-test.md`.

## At home, once

1. Download or clone this folder. If it's in Dropbox, let it finish syncing, then right-click it and choose **Make available offline**.
2. Install Python 3.10 or newer from python.org/downloads. Tick **Add python.exe to PATH**.
3. Open a terminal and run `pip install numpy`.

## Every time

Double-click **SheetCut.cmd**. Then open http://localhost:8610 in your browser; it's worth a bookmark. A SheetCut window that's still open comes back by itself. Leave the small black window open while you work, and close it to quit.

Keep it open on one PC at a time. If both PCs save the same job, Dropbox makes a "conflicted copy".

## Sharing it on your network

SheetCut can be opened from any PC on the network, at the address its black window shows. To keep it to the PC it runs on, start it with `--host 127.0.0.1`.

- There is no login: anyone on the network can open it, save jobs, and change the sheets. Everyone shares one practice cutter. **That includes the real cutter:** anyone on the network can move the head, load a job or stop one. Only the button on the machine starts a cut.
- It doesn't restart after a reboot. Restarting it clears the practice cuts.
- If port 8610 is busy it takes the next free one, up to 8619, and prints the address. After stopping it, wait a minute before starting it again.
- With `--host 127.0.0.1`, only the PC it runs on can open it, so phones can't.

## Your phone at the machine

Open the same address on your phone and you get a page made for it. It moves the head, calibrates, loads, pauses and stops, and works at the same time as the PC, on the same job. The [phone guide](phone.md) covers all of it.

## Letting an AI assistant work on the drawing

SheetCut has an MCP server, as LightBurn 2.3 does. An assistant such as Claude Code can see the open drawing, draw, move, combine and pack parts, change layers, and check the job. You watch it happen.

1. Add it to Claude Code once:

       claude mcp add --transport http sheetcut http://localhost:8610/mcp

2. Open the drawing you want to work on, then ask the assistant.

- **It can't save, open or load a job, move the head, change the sheets, or change a material.** Speed, power, height and kerf of a locked material are refused, and it can't set pierce or slow start at all. **Review any other cut setting it changes.**
- Each change is one Undo. It can only undo its own last change, and it waits while you have a dialog or the preview open.
- It's always on. It works on one window: the one you used last. **AI: …** shows at the top while it's doing something.
- It can also open the cutter's gas valve for up to a minute, or close it.
- The assistant has to run on the same computer as `server.py`. The window can be on any PC. There is no password, so any program on that computer can use it while SheetCut is open.
- If SheetCut takes a port other than 8610, the address changes too.

## New to laser cutting?

**Help > Cut your first part** is a short lesson in the real screen. You cut a name tag on a practice cutter, see what goes wrong, fix it, and put your own name on it. The same offer shows once, the first time you open SheetCut in a browser.

- Your own drawing, sheet and practice cuts are put away first, and come back when you leave. **Keep this tag** puts the tag on your sheet instead, clear of the old cuts.
- It has a pretend cutter of its own. The real cutter is let go first, and connected again when you leave.

## Try this first

1. **File > Open saved job > Example 100s of parts.** 280 parts, packed around the holes in a used sheet.
2. Press **Preview** to watch the cutting order. Click the work area to close it.
3. Bottom right, under **Machine control**, pick **Emulated**. While it's picked, nothing on the page reaches the real cutter, so Home, Park and the camera buttons at the top are off. Click the crosshair, then click solid metal to calibrate, as on the real one. Press **▶**, then the round button. Emulated cuts in real time, and its air always matches the job.
4. **File > New** when you're done, to clear your drawing and the practice cuts together. A practice cut counts as used metal until you do. With the real cutter connected, **New** is for a sheet you just put in: it also does everything **Find the holes in the sheet** does, and a box shows each step. A job still waiting for the button comes off the cutter first; a running cut is left alone.

Then open one of your own drawings: drop a DXF, SVG, LightBurn, Illustrator or PDF file, or a picture, onto the bed.

## The real cutter

Bottom right, under **Machine control**, with **MetalFab** picked. Type its address, as shown in xTool Studio, and press **Connect** on the title line. After that it connects by itself whenever SheetCut opens. If the cutter doesn't answer, it counts down 10 seconds and tries again. It stays connected; a lesson lets go of the cutter and connects again afterwards. The address `127.0.0.1` gives you the practice cutter, to try the panel.

- **▶** sends the job. Then press the button on the machine: nothing in SheetCut starts a cut. It won't load if the air is more than 5 PSI off, the lid or the drawer under the bed is open, there's an alarm, xTool Studio is open on this PC, or the job lies on metal that's already cut out. **Focus, nozzle and the sheet's position are up to you;** the panel shows what to set by hand.
- **While a job is loaded or running,** the panel shows the **run time**, counting up, the time **remaining** and the estimated **total**.
- **■ is not an emergency stop.** It cancels the job over the network. **⏸** pauses the cut, and the button on the machine carries on. Pausing hasn't been tried on the real cutter yet.
- **If a job is refused,** the reason stays in the message bar at the bottom.
- **Jog** with the arrows on the panel, by the step you pick beside them. The blue dashed square zooms to the sheet, and the camera takes a bed snapshot. The panel is laid out like the phone's.
- **Home** is the house in the bar at the top. It loads a laser-off job, and the head goes home once you press the blue button on the machine. **■** cancels. The head is raised before every move, and won't move with the lid open. You can also push it by hand: the position follows.
- **The camera buttons** are in the bar at the top, with **Home** and **Park** left of the snapshot. Park moves the head to the back and takes a snapshot too, without asking. For the close-up, click its button, then click the spot to look at: the head goes there first. Click the button twice to look where the head is now. Esc leaves aiming. The snapshot parks the head, takes two photos and swaps the background. Live view is one still after another, about 0.8 a second on the real cutter, with the FPS in the upper right corner. It stops during a job. If you press ▶ or calibrate while it's on, that waits for the picture being taken.
- **A different firmware** than the one this was written for asks you once before loading.
- **Restarting SheetCut:** the page reloads by itself, keeps your drawing, and connects again.
- **Bed photo correction:** `jobs/camera.json` holds `scale`, `x` and `y`, measured from holes at known positions. The photo shows a spot at p mm at p + (x, y) + scale × (p − 305). Without the file, the photo is only good to about 3 mm.
- Closing the browser takes a waiting job off the cutter after about 5 seconds. A refresh doesn't, and a cut that's running carries on.
- Closing SheetCut takes a waiting job off the cutter; that hasn't been tried on Windows yet, so look at the machine. A cut that's running carries on, and goes on the map as "how it ended isn't known".

## Sheets

The map belongs to the sheet on the bed: its outline, its snapshot and every cut.

- **Sheet > New sheet** starts an empty map.
- **The Already cut layer** shows what has been cut from this sheet. Pick the layer, select a cut and press Delete to take it off, for a job that didn't really cut. Select all takes them all. Undo puts them back. Cuts can't be moved.
- **Real cuts are added by themselves** when they end. A cut that was stopped partway counts as all cut. **Cuts on this sheet** is where you say how one came out. **Remove from the map** there takes one off, for a job that didn't really cut.
- **Find the holes in the sheet** is for a sheet you just put in. It parks the head, takes a new bed snapshot, clears the old cuts and the Keep out layer but leaves your parts, fits the outline to the sheet, and puts what it finds on the **Keep out** layer, where you can correct it. If the outline is off, unlock the **Sheet** layer and correct it. If the sheet's edges can't be found, it uses the outline you had. The snapshot is only good to a few mm, so a margin is added. Holes in the lights' reflection can be missed: draw those yourself. With Machine control on **Emulated**, it searches the snapshot already on screen instead, and leaves the cutter, the outline and the old cuts alone.
- **Keep out areas:** click the **Keep out** layer and draw round the area with any drawing tool, such as Freehand. **Fit on stock** stays out of it, and a part placed over it gets a warning. Opening a saved job keeps the areas you have now; if there are none, it brings its own.
- **Set the gas pressure** with **Open gas valve** in Machine control. Turn the regulator while the pressure shows live, then click again to close the valve. It closes by itself after a minute.
- **Calibrate the height sensor** with the crosshair button in Machine control. A plus follows the mouse, green over solid metal and red near a hole or an edge. Click, and the head goes there and calibrates. A yellow plus stays on that spot, here and on the phone, until you calibrate somewhere else or another sheet goes on. The red dot in a white ring is the laser. It's hidden during a cut. The button is gray until then, green while the cutter says it's calibrated, and red if the last try failed. Click it to try again. **File > New** clears it, because a new sheet needs a new calibration. The cutter seems to forget it when it's switched off. Without it a job would stop at its first cut with error E104, so ▶ stays off until the button is green. It's also off while the air is more than 5 PSI from what the job wants. The pressure is green in range, and red and blinking when it's off. The lid is green when it's closed, and red and blinking when it's open. Point at ▶ to see why it's off.
- **Move to here:** right-click a spot on the bed, and the head goes there, so you can see whether the red dot lands where the map says. **Zoom to selection** is on the same menu when something is selected.

## Finding things

| You want | Where |
|---|---|
| Lines and curves, smooth curve, freehand | Left toolbar: L, B, F |
| Rectangle, circle, ellipse, polygon, star, text | R, C, E, G, J, T |
| Edit points, trim, choose where a cut starts, measure | N, X, K, M |
| Align, space out, flip, turn, grid and ring of copies | Arrange menu |
| Weld, subtract, offset, round corners, stencil bridges, join ends | Shape menu |
| Pack parts onto the metal that's left | **Fit on stock**. A group is placed as one part, and nothing goes between its shapes |
| Text along a line, today's date | Shape menu |
| One copy per row of a list | **Arrange > Fill text from a list** |
| Try speeds, powers, heights, focus or air on scrap | Test menu |
| Start a new sheet, its outline, its holes | Sheet menu |
| Exact size while drawing | Click and move, press **Tab**, type the sizes, press **Enter**. Hold Shift for a square |
| Exact size and position | Boxes along the top. They take sums and inches: `100/3`, `1.5in`, `3/8"` |
| Select across layers | Hold **Alt** and drag a box, starting on an empty spot. It takes everything on every visible layer, Keep out and Already cut included. Hide or lock a layer to leave it out |
| Turn while dragging | Keep the left button down and click the right one. Each click turns what you're dragging 90° clockwise |
| Tips for the tool you're using | Point at the **?** at the top left of the work area, or press **?** |
| Pan and zoom | Hold Space or the middle button and drag; wheel to zoom |

**The bed shows three lines:** your drawing in its layer color, the jogs between cuts in dashed magenta with arrows for the direction, and the path the laser really takes, lead-in included, in bright green. An arrow marks the side each lead-in is on; zoom in and it becomes the real lead-in. A white dot marks where the first cut starts. **Hide path** at the top turns the path and jogs off. The jog from wherever the head is parked to the first cut isn't shown, because the head can be anywhere when you press the button.

**A different lead-in or overcut for some shapes:** right-click the layer's name under **Layers** and pick **Clone layer**. It copies the layer with its shapes, puts the copies beside the first ones, and selects them. Change the settings on the copy, and delete the shapes you don't want from either layer.

**Lead-in shape:** **curved** runs onto the line like a slip road instead of turning 90° onto it, so the head slows less on the finished edge. It affects holes, and parts that don't start at a square corner; a corner start already runs straight in. Where there's no room it stays straight. **On 22ga steel the straight 1 mm lead-in was cleaner:** in one test on 30 mm holes it left no dross, while a curved 3 mm one left a bit where the circle starts.

**Lead-out:** after a cut closes, the laser runs on and curves away into the scrap, so the head doesn't stop on the finished edge. Off unless you give it a length. In the same test, 1.5 mm made no difference.

**Jogs go round loose pieces.** A piece that is already cut free can tip up on a slat, and the head could hit it. Where there is no way round, the job says **Check first** and that jog is drawn in red. Tabs hold a piece down. Cut on metal on 2026-12-28: the head went round the loose pieces and nothing tipped.

**Shared cut lines:** straight sides exactly one kerf apart are cut once. Tick **Share cut lines** in **Fit on stock** (copies of one part) or in Grid of copies, or select a few parts and use **Arrange > Butt up to share cut lines**. Tabs can't be used on those parts. Cut on metal on 2026-12-28: four 25 mm squares came out whole and clean, within 0.05 mm.

**Pierce and slow start** are for thicker metal, under Cut settings. They belong to the material, so they can't be changed on a locked one. Pierce has been cut on 16ga, 14ga and 11ga steel. **Slow start hasn't been cut on metal yet.**

**Corner power** is under Cut settings, More settings. The head has to slow down at a sharp corner, and at full power that spot gets too hot and leaves dross. This turns the laser down just before the corner and back up just after it. It also turns it down at the very end of a cut. 0 is off. Too low, and the corner may not cut through. It belongs to the material, so it can't be changed on a locked one. On 16ga steel with oxygen, 60 % was best and 25 % didn't cut through.

**What comes loose:** after a practice cut, or from the View menu, the pieces that are cut all the way round lift off the sheet. Amber ones are inside a cutout, so nothing holds them to the part. The app can't know which pieces you want, or which way one will fall. Parts with tabs stay in the sheet.

**Notes:** point at the message along the bottom to read them. Small amber rings mark metal thinner than 1 mm between two cuts.

**Opening other files:** LightBurn projects (`.lbrn`, `.lbrn2`), Illustrator (`.ai`) and PDF open the same way as DXF and SVG.
- Only outlines come in. Turn text into outlines first; LightBurn's text already has them.
- LightBurn's tool layers, pictures, speeds and powers are left out.
- A PDF opens its first page, at the size it prints. If the drawing is to a scale, resize it.
- Illustrator files need **Create PDF Compatible File** ticked when they're saved, which is the usual setting.

**Text on a path:** select the text and one line or shape, then **Shape > Put text on a path**. The Shape panel then sets which side, how far along and how far away. The text keeps its own copy of the line, so moving the line later doesn't move the text. If the line was only there for the text, delete it or move it to Guides, or it will be cut.

**Text that changes:** these fill themselves in wherever they appear in a text.
- `{##}` is a number, with as many digits as there are `#`. Set it in the Shape panel. Grid of copies counts up from it.
- `{date}` is the day you typed or last changed the text. An older date gets a **Check first**; **Shape > Put today's date in** updates it.
- `{Name}` comes from the column called Name in **Arrange > Fill text from a list**. Paste rows from a spreadsheet and you get one copy of the selection for each.

**Test pieces:** **Test > Test pieces** makes a row of squares, each cut with a different speed, power, height, focus or air. Small holes along the edges number them. Focus and air are set by hand, so those pieces are cut one at a time: after each cut, use **Next test piece**, change the machine, and cut again without moving the sheet. To keep the best one, pick its layer and press **Save as material**. **Test > Work out the kerf** turns caliper measurements into a kerf.

**You work on one layer at a time:** only shapes on the layer you've clicked under **Layers** can be selected. A group is still picked whole. **Moving shapes to another layer:** select them and click the layer's name under **Layers**. Guides works too. To look at a layer's settings without moving anything, press Esc first.

**Inside or outside** is worked out for you: holes are cut on their inside, parts on their outside, and holes before the part around them. To override it, use **Cut side** on a shape, or **Cut on which side** on a layer.

**Locked materials can't be changed:** speed, power, height, kerf, pierce, slow start, corner power, focus, air and nozzle. To experiment, press **Copy to change**. Once your own material cuts well, **Lock settings** locks it too, for good. Lead-in, overcut, start and tabs can still differ by layer.

**Notes** under the air pressure belong to the material, not the drawing. They're saved as you type, for locked materials too.

**Metals:** 22ga steel with air comes tested and locked. Other materials say "Not locked yet" until you test and lock them. 18ga, 16ga, 14ga and 11ga steel have been tuned too: the numbers for [18ga](shop-test.md#18ga-steel-tuned-2026-12-29), [16ga](shop-test.md#16ga-steel-tuned-2026-12-29), [14ga](shop-test.md#14ga-steel-tuned-2026-12-30) and [11ga](shop-test.md#11ga-steel-tuned-2026-12-30).

**Material names** give the gauge, the thickness in inches and mm, and the gas: "18ga steel (0.047in / 1.19mm), air". So you can measure a sheet and pick the match. Name your own the same way, with no space before a unit.

**Focus and Air** are boxes under Cut settings, next to Speed. They remind you what to set at the machine by hand. When Cut settings is closed, its heading shows the layer's material, without the thickness.

## Compared with LightBurn

**Here:** layers with their own settings, DXF and SVG in and out, LightBurn, Illustrator and PDF in, all the drawing and point-editing tools above, text in any installed TrueType font, text on a path, serial numbers and lists, alignment, copies, welding, offset, automatic inside/outside, lead-ins, tabs, picture tracing, cut preview, bed snapshot, packing onto leftover stock.

**Not here:**
- Engraving, fills and photo engraving. This app only cuts.
- Barcodes.
- Corner-warp, mesh deform, rotary, print and cut.

## Good to know

- **What has been cut:** 22ga, 18ga, 16ga, 14ga and 11ga steel. On 22ga, a 30 mm square with a 10 mm hole measured 29.92 × 29.97 mm and 9.95 mm.
- **If the sheet has moved,** the old cuts on the map are in the wrong place. Use **Find the holes in the sheet** again.
- **A new copy of SheetCut** starts with a blank sheet the size of the bed. **File > New** finds the real one.
- **The outline is off?** click the lock on the **Sheet** layer and drag the corners of the dark blue line, or a whole edge. Every change is kept as you go. Click the lock again when you're done.
- Times are estimates.

## Known bugs

- After you scale or resize a shape, text height and corner radius can show the old size.
- **Remove repeated shapes** can also remove a different shape of the same size and position, such as a mirror image. Undo brings it back.
- Weld is Alt+W, because Ctrl+W closes the browser tab.
- A badly made SVG can use up the memory of the PC running the app.

## Folders

| | |
|---|---|
| `jobs` | Your saved jobs: a drawing (`.mfab.json`) and its cutter file (`.gcode.txt`). Your own materials are in `materials.json` and their notes in `material-notes.json` (both kept in git), and your sheets, snapshots and real cuts in `sheets` |
| `app` | The program |
| `tools` | The command-line loader used on 2026-12-27, and the parts the app uses to talk to the real cutter |
| `examples`, `parts` | The test pieces and the skull cut on 2026-12-27. The skull artwork isn't in the public repository |
| `captures` | Snapshots, calibration and Studio's own files, used by the tests |
| `docs/phone.md` | SheetCut on your phone |
| `docs/characterization.md` | Everything measured about the machine |
| `docs/plan.md` | What's built and what's next |
