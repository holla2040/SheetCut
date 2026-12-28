# SheetCut: start here

Draw, place and practise cuts without the MetalFab. Everything runs on your own PC, or one other PC on your network, and **this version cannot reach the real cutter**.

## At home, once

1. Download or clone this folder. If it's in Dropbox, let it finish syncing, then right-click it and choose **Make available offline**.
2. Install Python 3.10 or newer from python.org/downloads. Tick **Add python.exe to PATH**.
3. Open a terminal and run `pip install numpy`.

## Every time

Double-click **SheetCut.cmd**. Your browser opens the app. Leave the small black window open while you work, and close it to quit.

Keep it open on one PC at a time. If both PCs save the same job, Dropbox makes a "conflicted copy".

## Sharing it on your network

Run this from the project folder, then open `http://<that computer's address>:8610/` from any PC on the network:

    python3 app/server.py --host 0.0.0.0 --no-browser

- There is no login: anyone on the network can open it and save jobs. Everyone shares one practice cutter.
- It doesn't restart after a reboot. Restarting it clears the practice cuts.
- If port 8610 is busy it takes the next free one, up to 8619, and prints the address. After stopping it, wait a minute before starting it again.
- Without `--host 0.0.0.0`, only the PC it runs on can open it.

## Letting an AI assistant work on the drawing

SheetCut has an MCP server, as LightBurn 2.3 does. An assistant such as Claude Code can see the open drawing, draw, move, combine and pack parts, change layers, and check the job. You watch it happen.

1. In SheetCut, tick **File > Allow AI assistants (MCP)**. It shows the address and the command for Claude Code:

       claude mcp add --transport http sheetcut http://localhost:8610/mcp

2. Open the drawing you want to work on, then ask the assistant.

- **It can't save, open a job, load or run the practice cutter, or change a material.** Speed, power, height and kerf of a locked material are refused, and it can't set pierce or slow start at all. **Review any other cut setting it changes.**
- Each change is one Undo. It can only undo its own last change, and it waits while you have a dialog or the preview open.
- It works on one window: the last one where you ticked the box. The tick lasts until that tab closes or SheetCut restarts. **AI allowed** shows at the top while it's on; click that to stop it.
- The assistant has to run on the same computer as `server.py`. The window can be on any PC. There is no password, so any program on that computer can use it while it's ticked.
- If SheetCut takes a port other than 8610, the address changes too.

## Try this first

1. **File > Open saved job > Example 100s of parts.** 280 parts packed around the cuts made on 2026-12-27.
2. Press **Preview** to watch the cutting order.
3. In the right panel, scroll to **Practice cutter**. Press **Load**, then **Press the button**.
4. Try **Pretend a problem**: an alarm, a rejected file, or a pulled network cable.
5. **Clear practice cuts** when you're done, or **File > New** to clear your drawing and the practice cuts together. A practice cut counts as used metal until you do. The real holes always stay.

Then open one of your own drawings: drop a DXF, SVG, LightBurn, Illustrator or PDF file, or a picture, onto the bed.

## Finding things

| You want | Where |
|---|---|
| Lines and curves, smooth curve, freehand | Left toolbar: L, B, F |
| Rectangle, ellipse, polygon, star, text | R, E, G, J, T |
| Edit points, trim, choose where a cut starts, measure | N, X, K, M |
| Align, space out, flip, turn, grid and ring of copies | Arrange menu |
| Weld, subtract, offset, round corners, stencil bridges, join ends | Shape menu |
| Pack parts onto the metal that's left | **Fit on stock** |
| Text along a line, today's date | Shape menu |
| One copy per row of a list | **Arrange > Fill text from a list** |
| Try speeds, powers, heights, focus or air on scrap | Test menu |
| Exact size and position | Boxes along the top. They take sums and inches: `100/3`, `1.5in`, `3/8"` |
| Pan and zoom | Hold Space or the middle button and drag; wheel to zoom |

**The bed shows three lines:** your drawing in its layer color, the jogs between cuts in dashed magenta with arrows for the direction, and the path the laser really takes, lead-in included, in bright green. An arrow marks the side each lead-in is on; zoom in and it becomes the real lead-in. A white dot marks where the first cut starts. **Hide path** at the top turns the path and jogs off. The jog from wherever the head is parked to the first cut isn't shown, because the app doesn't know where the head is.

**A different lead-in or overcut for some shapes:** press **Clone layer**, change the settings on the copy, select the shapes, then click the copy's name under Layers.

**Lead-in shape:** **curved** runs onto the line like a slip road instead of turning 90° onto it, so the head slows less on the finished edge. It affects holes, and parts that don't start at a square corner; a corner start already runs straight in. Where there's no room it stays straight. A longer lead-in, 2 or 3 mm, helps it most. **Not cut on metal yet.**

**Lead-out:** after a cut closes, the laser runs on and curves away into the scrap, so the head doesn't stop on the finished edge. Off unless you give it a length; 1 to 2 mm is a sensible first try. **Not cut on metal yet.**

**Jogs go round loose pieces.** A piece that is already cut free can tip up on a slat, and the head could hit it. Where there is no way round, the job says **Check first** and that jog is drawn in red. Tabs hold a piece down.

**Shared cut lines:** straight sides exactly one kerf apart are cut once. Tick **Share cut lines** in Grid of copies, or select a few parts and use **Arrange > Butt up to share cut lines**. Tabs can't be used on those parts. **Not cut on metal yet.**

**Pierce and slow start** are for thicker metal, under Cut settings. They belong to the material, so they can't be changed on a locked one. **Not cut on metal yet.**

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

**Moving shapes to another layer:** select them and click the layer's name under **Layers**. Guides works too. To look at a layer's settings without moving anything, press Esc first.

**Inside or outside** is worked out for you: holes are cut on their inside, parts on their outside, and holes before the part around them. To override it, use **Cut side** on a shape, or **Cut on which side** on a layer.

**Locked materials can't be changed:** speed, power, height, kerf, pierce, slow start, focus, air and nozzle. To experiment, press **Copy to change**. Once your own material cuts well, **Lock settings** locks it too, for good. Lead-in, overcut, start and tabs can still differ by layer.

**Metals:** only 22 ga steel with air is tested and locked. Other materials say "Not locked yet" until you test and lock them.

## Compared with LightBurn

**Here:** layers with their own settings, DXF and SVG in and out, LightBurn, Illustrator and PDF in, all the drawing and point-editing tools above, text in any installed TrueType font, text on a path, serial numbers and lists, alignment, copies, welding, offset, automatic inside/outside, lead-ins, tabs, picture tracing, cut preview, bed snapshot, packing onto leftover stock.

**Not here:**
- Engraving, fills and photo engraving. This app only cuts.
- Barcodes.
- Corner-warp, mesh deform, rotary, print and cut.
- Moving the head, new bed snapshots, or loading the real cutter from this screen.

## Before any of this cuts real metal

- Files from this app pass the same checks as the ones that cut well on 2026-12-27, but **no file saved by this app has been cut yet**. Start with a small part.
- The machine's arm hides the front right corner of the sheet in the bed snapshot (the background, taken by the cutter's camera). I left that corner out of the sheet's outline, the dashed blue line. **Arrange > Adjust sheet outline** lets you change it; pick it again when you're done.
- Parts can be placed under the arm's shadow, where the snapshot shows nothing. Look at the sheet before you trust those spots.
- The bed snapshot is from 2026-12-27. If the sheet has moved since, the old cuts on the map are in the wrong place.
- Times are estimates.

## Known bugs

- After you scale or resize a shape, text height and corner radius can show the old size.
- **Remove repeated shapes** can also remove a different shape of the same size and position, such as a mirror image. Undo brings it back.
- Ctrl+W welds, but in a normal browser tab it closes the tab. Use **Shape > Weld into one**.
- A badly made SVG can use up the memory of the PC running the app.

## Folders

| | |
|---|---|
| `jobs` | Your saved jobs: a drawing (`.mfab.json`) and its cutter file (`.gcode.txt`). Your own materials are in `materials.json` |
| `app` | The program |
| `tools` | The command-line loader used on 2026-12-27, which does talk to the real cutter |
| `examples`, `parts` | The test pieces and the skull cut on 2026-12-27. The skull artwork isn't in the public repository |
| `captures` | Snapshots, calibration and Studio's own files, used by the tests |
| `docs/characterization.md` | Everything measured about the machine |
| `docs/plan.md` | What's built and what's next |
