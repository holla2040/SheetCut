# Shop test list

Written 2026-12-28 at the office. Everything here was built and tested on the practice cutter only. **SheetCut has never been connected to the real machine, and it has never moved the head.**

Do the parts in order. Stop at the first thing that looks wrong and write it down. Tick as you go; add a few words under **Result**.
Commands are for Linux; on Windows use `py -3` instead of `python3`. `<ip>` is the cutter's address, as shown in xTool Studio.

**If time is short:** parts 1 to 5. That proves connect, move, snapshot, load, cancel and one cut.

## 1. Start

- [ ] Wait for Dropbox to finish syncing. Close SheetCut on the other PCs, so two of them don't write the same files.
- [ ] Start SheetCut on a PC on the cutter's network and open it **on that same PC** at `http://localhost:8610`. The cutter's panel doesn't work from any other computer.
- [ ] Close xTool Studio.

Result:

## 2. Reading only: nothing moves

- [ ] `python3 tools/metalfab_head.py <ip> where` prints firmware `40.70.014.00.ht2`, the lid, and the head's X, Y, Z. Compare with the machine.
- [ ] Open the lid and run it again: it should say open. Close it.
- [ ] In the app, right panel, **The real cutter**: type the address, **Connect**. Air, lid and head should match the machine.

Result:

## 3. First head moves: bed clear, hand near the stop

Start from the command line, one move at a time. Each one asks for Enter first, and raises the head before it travels.

- [ ] `python3 tools/metalfab_head.py <ip> step Y 10`. Watch the head go **up** first, then 10 mm. Which way does it go? It should be towards the front. (At Y 0 the head is at the back.)
- [ ] `step X -10`: 10 mm to the left. (If the head is far left already, use `step X 10`.)
- [ ] `park`: up, then to the back.
- [ ] In the app: tick **I'm at the machine and the bed is clear**, jog 5 mm each way, then **Park at the back**.
- [ ] Open the lid and press a jog. It must refuse.

Result:

## 4. Cameras

- [ ] **Bed snapshot:** the camera button right of Snap. The arm goes to the back, two photos, new background. Is the front right corner of the sheet visible now?
- [ ] Do the old holes on the map sit on the holes in the photo? How far off, in mm? If the sheet has moved: **Sheet > Line up the sheet**.
- [ ] **Live view** of the bed and the close-up: the other two camera buttons. Roughly how many seconds per picture?
- [ ] **Line up with the red dot:** Sheet > Line up the sheet, jog until the dot is on a corner, **It's under the red dot now**. Is it better than clicking on the photo?
- [ ] **Sheet > Find the sheet and its holes.** Does it find the real holes? This has only seen a made-up photo.
- [ ] `python3 tools/metalfab_stream.py <ip>`: does the cutter send video? Keep what it prints.

Result:

## 5. Load, cancel, then the first cut

22 ga steel, focus -3, 100 PSI, ordinary 2 mm nozzle. Open each job with **File > Open saved job**, then **Sheet > Use the current sheet** if it says the outline differs,
then **Fit on stock**, because the sheet or the map may have changed since it was saved.

- [ ] **Shop 1 coupon** (30 mm square, 10 mm hole, about 3 s). Tick the checklist, **Load**, and **don't press the button**. The machine should show it's ready.
- [ ] Press **Cancel** in the app. The machine should go back to idle.
- [ ] Load it again and press the button on the machine. **First cut from a file SheetCut made.** Clean? Size by calipers?
- [ ] The cut shows up on the map by itself, and under **Sheet > Cuts on this sheet**. Add how it came out.
- [ ] Load it once more without moving it. It must refuse, because that metal is gone.

Result:

## 6. Better cuts, never tried on metal

- [ ] **Shop 2 lead-in and lead-out** (one plate, 114 x 40 mm, about 9 s). Three 30 mm holes, left to right: today's straight 1 mm lead-in; curved 3 mm; curved 3 mm with a 1.5 mm lead-out.
  Feel each hole's edge where the cut starts. Which one has the smallest mark?
- [ ] **Shop 3 shared lines** (four 25 mm squares, about 7 s). Do all four come out whole, clean on the shared sides, and 25.0 mm?
- [ ] **Shop 4 loose pieces** (six 22 mm squares with holes, about 18 s). Watch the head between cuts. Does it lift by itself? Does it go round pieces that are already loose? Does anything tip up?

Result:

## 7. If things go wrong on purpose

- [ ] Change the air by more than 5 PSI and press Load. It must refuse.
- [ ] With a job loaded and waiting, close SheetCut. The job should come off the machine. **On Windows this is untested, so look at the machine.**
- [ ] During a cut, unplug the PC's network for a few seconds. The cut should carry on, and the app should pick it up again.

Result:

## Leave for another day

Pierce and slow start (they need thicker metal and a new material), test-piece sets, and the tutorial.

## If the app can't load

The command-line loader made every cut on 2026-12-27 and doesn't use the new code:

    python3 tools/metalfab_load.py <ip> "jobs/Shop 1 coupon.gcode.txt" --test             # load, then cancel
    python3 tools/metalfab_load.py <ip> "jobs/Shop 1 coupon.gcode.txt" --cut --psi 100    # load, then you press the button

It uses the position saved in the file and doesn't check the map, so check the spot by eye. It doesn't record the cut on the sheet either.
