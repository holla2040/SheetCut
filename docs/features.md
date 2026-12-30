# SheetCut features

SheetCut is a drawing and job-planning app for the **xTool MetalFab 800 W laser cutter**. You draw or open a part, place it on the sheet that's really on the bed, check it, and load it onto the cutter.
It runs on your own PC, with the screen in your browser. It's an independent alternative to xTool Studio for cutting sheet metal, and the source is open (MIT license).

It's for people who own this cutter, or are thinking about one, and want to plan cuts on whole or partly used sheets. You can try nearly all of it without a cutter, on the built-in practice cutter.

- **SheetCut isn't affiliated with or supported by xTool.**
- **Nothing in it can start a cut.** It loads the job; only the button on the machine starts it.
- **It's new.** Its first cuts on the real machine were on 2026-12-28. [What has been tried on the real machine](#what-has-been-tried-on-the-real-machine) says what has and hasn't been proven.

All sizes are in mm, speeds in mm/s and air pressure in PSI.

![The main screen: a used sheet on the bed, Keep out areas in red, and a skull ready to cut in blue](images/main.jpg)

*A used 16ga sheet on the real machine. SheetCut found the old holes in the bed snapshot and marked them in red as Keep out areas. The skull in blue is the new part, with the laser path hidden. Check first is there because some jogs can't go round pieces that are cut loose.*

## Contents

1. [Drawing](#drawing)
2. [Editing and arranging](#editing-and-arranging)
3. [Text](#text)
4. [Opening, saving and exporting](#opening-saving-and-exporting)
5. [Layers](#layers)
6. [Cut settings and materials](#cut-settings-and-materials)
7. [Placing parts on the sheet](#placing-parts-on-the-sheet)
8. [Sheets and the map of old cuts](#sheets-and-the-map-of-old-cuts)
9. [Cameras](#cameras)
10. [Checks and preview](#checks-and-preview)
11. [Running the machine](#running-the-machine)
12. [Your phone](#your-phone)
13. [Safety](#safety)
14. [Test pieces and kerf](#test-pieces-and-kerf)
15. [Practice cutter and first lesson](#practice-cutter-and-first-lesson)
16. [AI assistants (MCP)](#ai-assistants-mcp)
17. [Command-line tools](#command-line-tools)
18. [What has been tried on the real machine](#what-has-been-tried-on-the-real-machine)
19. [Requirements and how to run it](#requirements-and-how-to-run-it)
20. [Current limits](#current-limits)

## Drawing

The work area is the 610 x 610 mm bed, seen from above, with a mm grid. X runs left to right, and Y from the back to the front.

| Tool | Key | What it does |
|---|---|---|
| Select | V | Moves, scales, stretches and turns shapes with handles |
| Edit points | N | Moves, adds and removes points and curve handles |
| Lines and curves | L | Click for corners, drag for curves. Shift keeps to 45° |
| Smooth curve | B | Runs a smooth curve through the points you click |
| Freehand | F | Hold and draw. The line is smoothed, and closes if you end near the start |
| Rectangle | R | Corner radius can be changed afterwards |
| Circle | C | Drawn from the center; you type the diameter |
| Ellipse | E | Shift makes it a circle |
| Polygon | G | 3 to 200 sides |
| Star | J | 3 to 200 points, with an adjustable inner size |
| Text | T | See [Text](#text) |
| Trim | X | Removes a piece of a line, up to where other lines cross it |
| Start point | K | Chooses where a shape's cut begins |
| Measure | M | Distance in mm and inches, distance across and down, and angle |

- **Type sizes while drawing.** Press Tab while drawing a rectangle, circle, ellipse, polygon or star, type the size, then press Enter.
- **Sums and inches.** Number boxes take entries such as `100/3`, `1.5in` and `3/8"`.
- **Snapping.** Shapes snap to corners, middles, centers and ends of other shapes, or to a 1, 5 or 10 mm grid. Alt ignores snapping for one move.
- **Alignment guides** show when a shape you're moving lines up with its neighbors.
- **Trace a picture.** Drop in a PNG, JPG, WebP or BMP and it's traced by itself, with the whole picture 100 mm wide. SheetCut works out the darkness, evens out shadows, ignores specks, and tells light art on a dark background from dark on light. Only when a picture is hard to trace, such as a shaded photo, do the settings open, with a preview.
- **Turn a photo into metal art.** Drop in a photo and choose **Make metal art**. Google's Gemini redraws it as flat black and white shapes, SheetCut ties loose pieces together with thin bridges, and the art is traced onto the sheet. It needs [your own Gemini API key](../README.md#photos-to-metal-art), and each redraw is a paid call.
- **Tips.** Point at the **?** at the top left of the work area, or press **?**. It shows tips for the tool you're using, and what each line color means.

![Make metal art, before the art goes on the sheet](images/metal-art.jpg)

*Metal art from a photo of a dog. Black is the metal that stays, and the thin blue lines are the bridges SheetCut added.*

![Tips behind the question mark](images/tips.jpg)

## Editing and arranging

### Selecting and moving

- Drag a box to the right to pick what's fully inside it, or to the left to pick whatever it touches.
- Hold Alt while dragging the box to pick from every visible, unlocked layer.
- When several shapes are selected, each one also gets its own handles.
- Click the right button while dragging to turn what you're holding by 90°.
- Arrow keys nudge by 1 mm, 10 mm with Shift, or 0.1 mm with Ctrl.
- Boxes along the top set exact X, Y, width, height, scale and angle. X and Y are the back left corner of the selection.
- Undo goes back up to 300 steps.
- You can select all, the rest, everything on a layer, or only open lines.

### Lining up and copying

- Align left, right, back, front or centers. Several shapes line up with the last one picked; a single shape lines up with the bed.
- Space shapes evenly, or match their width or height.
- Flip, turn by 90°, or center on the bed or the sheet.
- Group and ungroup. Groups can be inside other groups.
- **Grid of copies:** up to 3,000, with set gaps. Every other row can shift by half, and every other copy can turn by 180°.
- **Ring of copies:** up to 2,000 around a center, over a full circle or part of one.

### Changing shapes

- Weld shapes into one, subtract, keep the overlap, or keep all but the overlap.
- **Offset** outward, inward or both, with round or sharp corners, up to 50 outlines at a time.
- **Round corners**, on a whole shape or only the points you pick.
- **Stencil bridges** leave strips of metal that hold loose middles, such as the inside of an O.
- Join line ends that nearly touch, close open lines, break a shape apart, or make several into one.
- Smooth and simplify a shape, staying within a distance you set.
- Remove repeated shapes that lie on top of each other.

## Text

- Uses the TrueType fonts installed on the PC and turns them into outlines to cut.
- You set the height of the capitals in mm (0.5 to 600), letter spacing, line spacing and alignment.
- **Bend** wraps text around a circle, up to 350° either way.
- **Text on a path** follows any line or shape. You choose the side, slide it along, and set its distance from the line.
- **Stencil bridge** is a setting on the text, so the bridges stay when you change the words.
- Letters that run into each other, as in script fonts, are joined into one outline.
- It tells you which characters a font doesn't have.

Some text fills itself in:

| You type | You get |
|---|---|
| `{##}` | A number with that many digits. Grid of copies counts up from it |
| `{date}` | The date. An older date gives a warning, and one command updates it |
| `{Name}` | The value from a column called Name. Paste rows from a spreadsheet or CSV and you get one copy for each row |

## Opening, saving and exporting

| File | Open | Export | Notes |
|---|---|---|---|
| DXF | Yes | Yes | Reads lines, arcs, circles, ellipses, polylines, splines and blocks. Text files only, not binary DXF |
| SVG | Yes | Yes | Curves stay curves. Clones are expanded. Text must be outlines |
| LightBurn (`.lbrn`, `.lbrn2`) | Yes | | Outlines only. Tool layers, pictures, speeds and powers are left out |
| PDF | Yes | | First page, at the size it prints. Hidden layers stay out |
| Illustrator (`.ai`) | Yes | | Needs "Create PDF Compatible File". Older PostScript-based files have a reader too, tested only on a made-up sample |
| PNG, JPG, WebP, BMP | Traced | | See [Drawing](#drawing) |
| SheetCut job (`.mfab.json`) | Yes | Saved | The full drawing with its layers and settings |

- Drop files on the bed or open them from the menu, several at once if you like. They go on a cut layer, whichever layer you were on.
- If a drawing doesn't say what its units are, SheetCut asks.
- It lists what it left out, such as text or pictures.
- Export writes the selected shapes, or everything on the cut layers, in mm. DXF export turns curves into fine polylines and keeps plain circles as circles.
- **Save** keeps the drawing and, if the job passes its check, the G-code beside it. It asks before replacing another job.
- The open drawing is also kept in the browser, so it's still there after a refresh or restart.

## Layers

- Each cut layer has its own color, material and cut settings.
- Layers are cut in order, and **Cut sooner** moves one up.
- A layer can be renamed, hidden, locked, or left out of the cut.
- **Cut settings** has the layer's material and numbers. Close it, and its heading shows the material, without the thickness.
- **Clone layer** copies a cut layer with its settings and its shapes. Right-click the layer's name to get it.
- Click a layer's name to move the selected shapes to it.
- You work on one layer at a time, so shapes on other layers don't get picked by accident.

Four kinds of layer are never cut:

| Layer | For |
|---|---|
| Guides | Construction lines, and lines for text to follow |
| Sheet | The sheet's outline. Locked until you want to change it |
| Keep out | Areas that parts must stay clear of |
| Already cut | What has been cut from this sheet |

## Cut settings and materials

### Settings on each layer

| Setting | Range | What it does |
|---|---|---|
| Speed | 1 to 400 mm/s | |
| Power | 1 to 100 % | |
| Height | 0.1 to 20 mm | Nozzle height above the sheet |
| Kerf | 0 to 2 mm | Full width of the slot. Half goes on the scrap side |
| Focus | -20 to 20 mm | A reminder. You set it at the machine by hand |
| Air | 0 to 150 PSI | A reminder too. The air you set at the machine is checked against it |
| Lead-in | 0 to 20 mm | Starts the cut in the scrap. Straight or curved |
| Lead-out | 0 to 20 mm | Curves away into the scrap after the cut closes |
| Corner power | 10 to 100 %, or 0 for off | Turns the laser down near sharp corners, where the head slows and the metal gets hot |
| Outlines start | corner or mid-side | Where the outside of a part begins |
| Cut side | automatic, inside, outside, on the line | Can also be set for one shape |
| Tabs | 0 to 50 per part | Hold a part in the sheet. Outer outlines only |
| Overcut | 0 to 20 mm | Runs on past the start |
| Pierce | none, one or two steps | Power, time, height, duty, frequency and wait for each |
| Slow start | 0 to 50 mm | A slower first stretch, at its own speed and height |

### What it works out for you

- **Inside or outside.** Holes are cut on their inside and parts on their outside, however deeply they're nested.
- **Lead-ins** go on the scrap side and are shortened where there's little room.
- **Order.** Holes are cut before the part around them, and the nearest cut usually comes next.
- **Jogs around loose pieces.** A piece that's already cut free can tip up on a slat. The head goes around it where it can, and a cut may start somewhere else to make that possible. Pieces under 6 mm are ignored.
- **Clean-up.** Loose line ends within 0.05 mm are joined, and an outline drawn twice is cut once.
- **Shared cut lines.** Straight sides exactly one kerf apart are cut once. Not together with tabs.

### Materials

- A material holds the speed, power, height, kerf, lead-in, start, pierce, slow start and corner power, plus the focus, air pressure and nozzle you set by hand.
- **Names give the thickness,** such as "22ga steel (0.030in / 0.76mm), air", so you can measure a sheet and pick the match. Give your own names the same form.
- **One material comes tested and locked: 22ga steel with air.**

  | Speed | Power | Height | Kerf | Lead-in | Focus | Air | Nozzle |
  |---|---|---|---|---|---|---|---|
  | 120 mm/s | 100 % | 0.3 mm | 0.084 mm | 1 mm, corner start | -3 | 100 PSI | ordinary 2 mm |

- **18ga steel with air has been tuned** on the same machine. Its numbers: 70 mm/s, 100 %, height 0.3 mm, kerf 0.11 mm, focus -2, 100 PSI, ordinary 2 mm nozzle.
- **16ga steel with oxygen has been tuned** too: [the numbers](shop-test.md#16ga-steel-tuned-2026-12-29).
- **14ga and 11ga steel with oxygen have been tuned** as well: the numbers for [14ga](shop-test.md#14ga-steel-tuned-2026-12-30) and [11ga](shop-test.md#11ga-steel-tuned-2026-12-30).
- **8 mm (5/16) steel with oxygen cuts through** with xTool's settings and a kerf of 0.7 mm, picked from one measured piece.
- All the tuned ones are in `jobs/materials.json`, which is kept in git with their notes.
- A second built-in entry has xTool Studio's own 22ga settings. It isn't locked.
- A locked material can't be changed or deleted in the app. **Copy to change** makes one you can experiment with.
- Every material has a **Notes** box, for what you saw when you cut it. It's saved as you type, and a locked material can have notes too.
- When your own material cuts well, **Lock settings** locks it for good.
- SheetCut warns you if one job mixes layers that need different focus or air settings.

![The Layers and Cut settings panels](images/layers.jpg)

## Placing parts on the sheet

**Fit on stock** packs parts onto the metal that's left. It keeps clear of the sheet's edges, old cuts, Keep out areas and other parts.

- Places the selected parts, or all of them, up to 3,000 at a time.
- You set the gap between parts and the gap to edges and old cuts. Both start at 2 mm.
- Turning can be off, half turns, quarter turns or any 30° step.
- Starts from the corner you choose.
- Makes a set number of copies, or **as many as will fit**.
- Works from the real shape of a part, not a box around it.
- Holes stay with their part, and a group is placed as one part.
- Can place copies of one part so they share cut lines.
- Tells you how many parts didn't fit, and leaves those where they were.

**Butt up to share cut lines** lines up a few parts by hand, one kerf apart.

## Sheets and the map of old cuts

SheetCut keeps a map of the sheet on the bed, so you can use up leftovers.

- A new copy of SheetCut starts with a blank sheet the size of the bed.
- The map holds the sheet's outline, its bed snapshot and every cut made from it.
- **Real cuts are added by themselves** when they end. Each one keeps its G-code, settings, time and air pressure readings.
- You can record how a cut came out (clean, ridge, dross, not cut through) and add a note.
- A job stopped partway counts as fully cut, to be safe.
- You can take a cut off the map if it didn't really happen.
- **New sheet** starts an empty map of the size you give.
- **File > New**, with the cutter connected, is for a sheet you just put in. It takes a job that's still waiting for the button off the cutter, but leaves a running cut alone. Then it parks the head, takes a snapshot, starts a new map, finds the sheet's edges and then looks for its holes. If the edges can't be found, it uses the outline from before.
- **Find the holes in the sheet** marks holes from the snapshot on the Keep out layer. Sliders adjust it, a margin is added (0.5 mm to start with), and you can correct the result by hand. On **Emulated**, it searches the snapshot already on screen.
- **The sheet's outline** is the dark blue line on the **Sheet** layer. Unlock that layer to drag its corners, or a whole edge. Every change is kept as you go. The outline can't be deleted or moved to another layer.

![Find the holes in the sheet](images/find-holes.jpg)

*Blue is the outline of the sheet, orange the holes it found.*

## Cameras

These use the cutter's own two cameras and need the cutter connected.

- **Bed snapshot.** Parks the head at the back, takes two photos under different lights, combines them to reduce glare, and flattens them to bed mm. The result becomes the background you place parts on.
- **Live view of the whole bed.** One still after another, about 0.8 per second on the real machine. The rate shows in the corner.
- **Live close-up.** Click the spot you want and the head goes there. The picture covers 160 x 132 mm and is drawn in place on the bed.
- **Photo correction.** An optional file can correct the bed photo for your machine. On the one machine measured, it brought that photo to within about 0.3 mm on average and 0.8 mm at worst. That covered only part of the bed. Without it, positions were 2 to 3 mm off at the right side.

Don't place a part right up to an edge by eye. Leave a margin, or check with the close-up.

## Checks and preview

SheetCut builds the real cutting file after every change and checks it.

**These stop the job:**

- A part off the bed
- Outlines that cross, touch, or cross themselves
- Two cuts so close that the kerfs run into each other
- No room for the lead-in on the outside of a part

**These say "Check first":**

- A part over metal that's already cut out, past the sheet's outline, or in a Keep out area. Loading on the real cutter is also refused if the job lies on a recorded cut
- A jog with no way around loose pieces
- Settings that don't match a locked material
- Layers that need different hand settings
- Text with an old date, or text longer than its line

**These are notes:**

- Metal thinner than 1 mm between cuts, with the places marked
- Loose pieces narrower than the gap between the slats (about 48 mm), which can drop or tip up
- Outlines too small or detailed to get near the set speed
- Shortened lead-ins and open lines

You also get the number of parts and cutouts, the cutting length, an estimated time and the average speed, all on the line at the bottom of the screen. Point at that line to see every warning and note at once.

**Ways to look at the job:**

- **Path view** draws the real laser path in green, lead-ins included, and the jogs in magenta with arrows. A dot marks the first cut.
- **Preview** plays the job at 1, 5, 20 or 100 times real speed, with a slider for the time.
- **What comes loose** lifts off every piece that's cut free. It marks pieces inside a cutout that nothing holds, and parts still held by tabs.
- **Filled view** shades the metal parts you'll end up with.

![What comes loose](images/comes-loose.jpg)

*Every piece that will be cut free.*

## Running the machine

The **Machine control** panel works in a browser on any PC on your network, and there's a page for [your phone](#your-phone). At the top, pick **MetalFab** for the real cutter or **Emulated** for the practice one. Both have the same buttons.

- **Connect** with the cutter's network address. After that it connects by itself when SheetCut opens. If the cutter doesn't answer, it tries again every 10 seconds.
- **Status:** air pressure, lid, head position and alarms. While a job is loaded or running, also the run time, the time remaining and the estimated total. Air turns red and blinks when it's more than 5 PSI off what the job wants. The lid does when it's open. Both are green when they're right.
- **What to set by hand:** focus, air pressure and nozzle are shown for the layer you're on. SheetCut can't set them.
- **Jog** by 1, 5, 10 or 50 mm. The head goes up before every move.
- **Park** sends the head to the back and takes a new bed snapshot.
- **Home** starts only after you press the button on the machine.
- **Move to here:** right-click a spot on the bed and the head goes there, so you can check that the red dot lands where the map says.
- **Open gas valve**, so you can set the regulator while the gas flows and the pressure stays on the screen. Click again to close it. It also closes by itself after a minute, or as soon as you move the head, take a bed snapshot or load a job. It isn't on the phone.
- **Calibrate the height sensor:** click a spot of solid metal. The marker is green over metal and red near a hole or edge. A yellow plus then stays on that spot, on the PC and the phone, until another sheet goes on the bed.
- **Laser position:** a red dot in a white ring shows on the bed picture where the laser is, on the PC and the phone. It's hidden during a cut, because the cutter isn't asked for its position then.
- **Load (▶)** sends the job. The machine then waits for its button.
- **Pause (⏸)** stops the cut where it is. Only the button on the machine carries on. Not tried on the real cutter yet.
- **Zoom to sheet** fills the view with the sheet.
- **Cancel (■)** takes the job off over the network. It is **not** an emergency stop.
- **Dropped connection:** SheetCut keeps trying for about a minute to pick up a running job again. The cutter carries on by itself.

![Machine control](images/machine-control.jpg)

*Machine control on Emulated. The round button stands in for the one on the machine, and isn't there on MetalFab.*

### Load is refused when

- the height sensor isn't calibrated
- the lid is open
- the air is more than 5 PSI off
- the cutter is busy or has an alarm
- the job lies on metal that's already cut out
- xTool Studio is open on the same Windows PC

If the cutter's firmware isn't the version SheetCut was written for (40.70.014.00.ht2), it asks before loading.

## Your phone

Press the phone button right of **Fit to sheet** and scan the code with a phone on the same Wi-Fi. It gets a page of its own. There's no login and nothing to pair.

- **The phone and the PC both work at any time,** on the same job and the same cutter.
- **It shows** the bed with the job on it, what to set by hand, the live air, lid and position, and the job times.
- **It can** jog, home, park, calibrate, move the head to a spot you touch, take a bed photo, load, pause and cancel.
- **It can't** start a real cut or carry on after a pause. Only the button on the machine does.
- **Not tried on the real cutter yet.**

![The phone page, before a cut and during one](images/phone.jpg)

The [phone guide](phone.md) has the details.

## Safety

- **There is no start command** anywhere in the program. The part that talks to the cutter has a fixed list of requests it may send, and blocks everything else.
- The lid, emergency stop and alarms stay with the machine. SheetCut never changes or bypasses them.
- The head won't move during a job, with the lid open, or while there's an alarm.
- The finished G-code is read back by a separate check that refuses unknown commands and anything off the bed.
- If you close the browser while a job is waiting for the button, the job is taken off the cutter after about 5 seconds.
- **There's no login.** Anyone on your network can open SheetCut, and move the head, load a job or stop one on the real cutter. Only the button on the machine starts a cut. Start it with `--host 127.0.0.1` to keep it to the PC it runs on.
- The app only connects to private network addresses.

**You still have to** set the focus, air and nozzle, make sure the sheet is where the map says, and stay with the machine while it cuts.

## Test pieces and kerf

- **Test pieces** makes a row of 2 to 10 squares, each cut with a different speed, power, height, focus or air pressure.
- Squares are 20 to 150 mm. Small holes along the edges number them.
- A locked material is copied first, so its own numbers don't change.
- Focus and air are set by hand, so those pieces are cut one at a time. **Next test piece** moves on to the next.
- **Work out the kerf** turns caliper measurements of a part, a hole or both into a kerf value.

## Practice cutter and first lesson

- **The practice cutter** runs on the same PC and uses the same loading code as the real one. You press a pretend button to start the cut.
- It runs in real time, and has to be calibrated before the first load, like the real one. Its air always matches the job.
- Practice cuts show on the map as used metal until you pick **File > New**.
- **What comes loose** shows by itself after a practice cut finishes.
- **Cut your first part** is a five-step lesson for people new to laser cutting. You cut a name tag, see the middles of the letters fall out, fix it with stencil bridges, and put your own name on it. Your own drawing is put away first and comes back afterwards.

The practice cutter can't tell you whether a real cut will be clean.

![The first lesson](images/lesson.jpg)

## AI assistants (MCP)

SheetCut has a built-in MCP server. An assistant that supports MCP, such as Claude Code, can work on the drawing you have open while you watch.

- **It has 20 tools.** It can read the drawing, look at the bed, draw, add text, import SVG and DXF, move, copy, combine and delete shapes, fit parts on the sheet, set up layers, and check the job.
- **It can't** save, open or load a job, move the head, change the sheet or its record of cuts, or change a material.
- It can't change the speed, power, height or kerf of a locked material. It can change other cut settings, so review those before cutting.
- Each change is one Undo step. It can undo only its own last change.
- It waits while you have a dialog or preview open, or are in the middle of an edit.
- At the cutter it can do one thing: open the gas valve for up to a minute, or close it.
- Only an assistant on the same computer can connect. There's no password, so any program on that computer can use it while SheetCut is open.

## Command-line tools

These are in the `tools` folder and work without the app.

| Tool | What it does |
|---|---|
| `metalfab_gcode.py` | Turns a DXF or SVG into G-code and a preview picture. Has kerf, lead-in, tabs, overcut, slow start and pierce. No network code |
| `metalfab_load.py` | Checks a G-code file and loads it, then cancels (`--test`) or waits for the button on the machine (`--cut`) |
| `metalfab_head.py` | Shows where the head is, moves it one step, or parks it. Asks before each move |
| `metalfab_snap.py` | Takes one still from either camera, or reads a camera's calibration |
| `metalfab_overlay.py` | Draws a cut path on a close-up snapshot. Needs ffmpeg |
| `metalfab_read.py` | Reads the cutter's information and settings. Changes nothing |
| `metalfab_stream.py` | Listens for video from the cutter. None has been seen so far |

The repository also has [notes on everything measured about the machine](characterization.md): its G-code, network protocol, cameras and test cuts.

## What has been tried on the real machine

All of this was on one machine with air, on 22ga steel unless it says otherwise. The full record is in [shop-test.md](shop-test.md).

**Cut on 2026-12-28 with jobs from the app:**

| Test | Result |
|---|---|
| 30 mm square with a 10 mm hole | Clean edges. Measured 29.92 x 29.97 mm, hole 9.95 mm |
| Four 25 mm squares with shared cut lines | All whole and clean, within 0.05 mm of size |
| Six 22 mm squares with holes | The head went around the loose pieces, and nothing tipped |
| Straight 1 mm lead-in on a 30 mm hole | No dross |
| Curved 3 mm lead-in, with and without a 1.5 mm lead-out | A bit of dross where the circle starts. The straight 1 mm lead-in is the better choice so far |
| 25 mm square with a 10 mm hole, with and without a 1 mm overcut | Both look fine. No clear difference by eye |
| Two 0.5 mm tabs on a part | The tabs came out as they should |

**Cut on 2026-12-29:** a second gauge, 18ga steel, [tuned from start to finish](shop-test.md#18ga-steel-tuned-2026-12-29). A 25.40 x 47.00 mm coupon measured 25.38 x 47.01 mm. Then a third, [16ga steel on oxygen](shop-test.md#16ga-steel-tuned-2026-12-29): a 28 x 50 mm sample measured 28.03 x 49.91 mm.

**Cut on 2026-12-30:** a fourth gauge, [14ga steel on oxygen](shop-test.md#14ga-steel-tuned-2026-12-30). A 28 mm square measured 27.92 mm. Then a fifth, [11ga steel on oxygen](shop-test.md#11ga-steel-tuned-2026-12-30), where 5 PSI left no dross.

**Also worked on the real machine:** connecting, status, jogging, parking, homing, bed snapshots, live view, close-up, height sensor calibration, loading, canceling a waiting job or one in the middle of a cut, taking a waiting job off when the browser is closed, and recording cuts on the map. It also refused to jog with the lid open, and to load with the wrong air pressure or on metal already cut.

**Finding holes works, but needs checking.** It can miss holes under the reflection of the lights and mark places that aren't holes.

**The day before,** the command-line tools cut 13 parts, one with 147 outlines. That's where the locked 22ga settings come from.

**Not proven on the real machine:**

- Slow start, which needs thicker metal, and any metal other than 22ga, 18ga, 16ga, 14ga and 11ga steel
- Test-piece sets
- Picking up a job after a dropped connection
- Taking a waiting job off when the SheetCut program itself is closed, not just the browser

These have run on the practice cutter or in the automated tests only.

## Requirements and how to run it

- An xTool MetalFab 800 W cutter on your network. You don't need one to draw, plan and practice
- A Windows or Linux PC with Python 3.10 or newer and numpy
- A current web browser
- [Potrace](https://potrace.sourceforge.net/), if you want the smoothest tracing. Without it, SheetCut uses a simpler tracer of its own
- Your own Gemini API key, only for **Make metal art**. The README says how to set it up

New to it? The [quick start guide](quick-start.html) takes you from installing it to cutting a real part.

On Windows, install Python and the packages in `requirements.txt`, then double-click `SheetCut.cmd`. Or, in a terminal:

    pip install -r requirements.txt
    python3 app/server.py

Then open `http://localhost:8610` in your browser. Other PCs and phones on your network can open it at the address in its window. For this PC only:

    python3 app/server.py --host 127.0.0.1

To connect Claude Code on the same computer:

    claude mcp add --transport http sheetcut http://localhost:8610/mcp

The [user guide](user-guide.md) explains the rest. Close xTool Studio before connecting to the cutter, and work through the [shop test list](shop-test.md) before relying on SheetCut with your own machine.

## Current limits

- **One machine.** It has been used on a single MetalFab with one firmware version. Yours may differ.
- **One locked material.** You have to test anything else yourself.
- **Cutting only.** No engraving, fills, photo engraving, barcodes or rotary.
- **Metal art hasn't been cut yet.** The bridges and thin lines haven't been tried in metal.
- **Pause hasn't been tried on the real cutter.** Neither has the phone page. Keep a hand near the machine's own stop the first time.
- **No way back to an earlier sheet.** Its map stays in a file, but there's no menu to reopen it.
- **One setting is for one shop.** The warning for too much air is fixed at 110 PSI.
- **Times are estimates.** A job estimated at about 9 s took 12 s.
- **Fonts:** TrueType only, from the usual Windows and Linux font folders.
- **Curves** are sent to the cutter as short straight lines, not true arcs.
