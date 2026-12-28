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

## Try this first

1. **File > Open saved job > Example 100s of parts.** 280 parts packed around the cuts made on 2026-12-27.
2. Press **Preview** to watch the cutting order.
3. In the right panel, scroll to **Practice cutter**. Press **Load**, then **Press the button**.
4. Try **Pretend a problem**: an alarm, a rejected file, or a pulled network cable.
5. **Clear practice cuts** when you're done. A practice cut counts as used metal until you do.

Then open one of your own drawings: drop a DXF, an SVG or a picture onto the bed.

## Finding things

| You want | Where |
|---|---|
| Lines and curves, smooth curve, freehand | Left toolbar: L, B, F |
| Rectangle, ellipse, polygon, star, text | R, E, G, J, T |
| Edit points, trim, choose where a cut starts, measure | N, X, K, M |
| Align, space out, flip, turn, grid and ring of copies | Arrange menu |
| Weld, subtract, offset, round corners, stencil bridges, join ends | Shape menu |
| Pack parts onto the metal that's left | **Fit on stock** |
| Exact size and position | Boxes along the top. They take sums and inches: `100/3`, `1.5in`, `3/8"` |
| Pan and zoom | Hold Space or the middle button and drag; wheel to zoom |

**The bed shows two lines:** your drawing in its layer color, and the path the laser really takes, lead-in included, in bright green. An arrow marks the side each lead-in is on; zoom in and it becomes the real lead-in. **View > Show the real cut path** turns it off.

**A different lead-in or overcut for some shapes:** press **Clone layer**, change the settings on the copy, select the shapes, click the copy's name under Layers, then **Move selected here**.

**Inside or outside** is worked out for you: holes are cut on their inside, parts on their outside, and holes before the part around them. To override it, use **Cut side** on a shape, or **Cut on which side** on a layer.

**Locked materials can't be changed:** speed, power, height, kerf, focus, air and nozzle. To experiment, press **Copy to change**. Once your own material cuts well, **Lock settings** locks it too, for good. Lead-in, overcut, start and tabs can still differ by layer.

**Metals:** only 22 ga steel with air is tested and locked. Other materials say "Not locked yet" until you test and lock them.

## Compared with LightBurn

**Here:** layers with their own settings, DXF and SVG in and out, all the drawing and point-editing tools above, text in any installed TrueType font, bent text, alignment, copies, welding, offset, automatic inside/outside, lead-ins, tabs, picture tracing, cut preview, bed photo, packing onto leftover stock.

**Not here:**
- Engraving, fills and photo engraving. This app only cuts.
- Text along any path (it bends to an arc only), variable text, barcodes.
- Opening `.lbrn`, `.ai` or `.pdf` files. Export those as SVG or DXF.
- Corner-warp, mesh deform, rotary, print and cut.
- Moving the head, new camera photos, or loading the real cutter from this screen.

## Before any of this cuts real metal

- Files from this app pass the same checks as the ones that cut well on 2026-12-27, but **no file saved by this app has been cut yet**. Start with a small part.
- The machine's arm hides the front right corner of the sheet in the photo. I left that corner out of the stock. Unlock the **Stock** layer to change the outline.
- Parts can be placed under the arm's shadow, where the photo shows nothing. Look at the sheet before you trust those spots.
- The photo is from 2026-12-27. If the sheet has moved since, the old cuts on the map are in the wrong place.
- Times are estimates.

## Known bugs

- **Fit on stock can place a part over a hole that's already there,** if that hole was cut with tabs or overcut. Check by eye.
- Mirrored DXF ellipses, splines and old-style polylines can come in at the wrong place.
- After you scale or resize a shape, its chosen start point can move, and text height and corner radius can show the old size.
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
| `captures` | Photos, calibration and Studio's own files, used by the tests |
| `MetalFab-characterization.md` | Everything measured about the machine |
| `MetalFab-software-plan.md` | What's built and what's next |
