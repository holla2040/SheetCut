# Shop test list

Written 2026-12-28 at the office. Everything here was built and tested on the practice cutter only. **SheetCut has never been connected to the real machine, and it has never moved the head.**

Do the parts in order. Stop at the first thing that looks wrong and write it down. Tick as you go; add a few words under **Result**.
Commands are for Linux; on Windows use `py -3` instead of `python3`. `<ip>` is the cutter's address, as shown in xTool Studio.

**If time is short:** parts 1 to 5. That proves connect, move, snapshot, load, cancel and one cut.

## 1. Start

- [ ] Wait for Dropbox to finish syncing. Close SheetCut on the other PCs, so two of them don't write the same files.
- [x] Start SheetCut on a PC on the cutter's network and open it **on that same PC** at `http://localhost:8610`. The cutter's panel doesn't work from any other computer.
- [x] Close xTool Studio.

Result: 2026-12-28, Windows PC at the shop. Runs on port 8610; xTool Studio not running on this PC.

## 2. Reading only: nothing moves

- [x] `python3 tools/metalfab_head.py <ip> where` prints firmware `40.70.014.00.ht2`, the lid, and the head's X, Y, Z. Compare with the machine.
- [x] Open the lid and run it again: it should say open. Close it.
- [x] In the app, right panel, **The real cutter**: type the address, **Connect**. Air, lid and head should match the machine.

Result: `where` gave firmware 40.70.014.00.ht2, lid closed, head X 336.43, Y 0.063, Z 0. Lid opened: it said open. Air, lid and head in the app all match the machine.

## 3. First head moves: bed clear, hand near the stop

Start from the command line, one move at a time. Each one asks for Enter first, and raises the head before it travels.

- [x] `python3 tools/metalfab_head.py <ip> step Y 10`. Watch the head go **up** first, then 10 mm. Which way does it go? It should be towards the front. (At Y 0 the head is at the back.)
- [x] `step X -10`: 10 mm to the left. (If the head is far left already, use `step X 10`.)
- [x] `park`: up, then to the back.
- [x] In the app: jog 5 mm each way, then **P** to park.
- [x] Open the lid and press a jog. It must refuse.

Result: `step Y 10` moved 10 mm to the front, as expected. The head was already up (Z 0), so the lift was not tested. `step X -10` went left, 9.97 mm by the cutter's own reading. `park` went to Y 0.06. In the app, 5 mm jogs all four ways and Park at the back were all correct. With the lid open, a jog was refused.

## 4. Cameras

- [x] **Bed snapshot:** the camera button right of Snap. The arm goes to the back, two photos, new background. Is the front right corner of the sheet visible now?
- [x] Do the old holes on the map sit on the holes in the photo? How far off, in mm? If the sheet has moved: **Sheet > Line up the sheet**.
- [ ] **Live view** of the bed and the close-up: the other two camera buttons. Roughly how many seconds per picture?
- [ ] **Line up with the red dot:** Sheet > Line up the sheet, jog until the dot is on a corner, **It's under the red dot now**. Is it better than clicking on the photo?
- [ ] **Sheet > Find the sheet and its holes.** Does it find the real holes? This has only seen a made-up photo.
- [x] `python3 tools/metalfab_stream.py <ip>`: does the cutter send video? The channel opened and stayed silent for 10 s. It may want a request first, so it's still not known.

Result: the 11:13 snapshot worked. The arm is out of the way and the front right area is visible up to the right edge of the photo. The sheet runs past that edge; the user says its corner is in the clamp.
  Old holes, measured in that snapshot: against the map they sit 0 to 0.5 mm left near X 325, 1 to 1.7 mm left near X 480, and 2 to 2.8 mm left near X 590. Front to back they're from 0.4 mm forward to 1.1 mm back. The gap grows across the bed, so it's distortion in the photo and not a moved sheet; the user agrees. The user confirmed in the live close-up that the map's lines sit on the real holes, so the map is right and the sheet hasn't moved. A correction fitted to 14 holes at known positions (scale -0.74 %, shift -0.5, -0.4 mm) brings that same photo to within 0.5 mm of the map, 0.8 mm at worst. Not yet checked on a new snapshot. The live close-up works on the real cutter, after a reload and Connect. The user pushed the head by hand to the front right, raised: it read X 615.46, Y 540.44. Jogging 1 mm at a time, SheetCut won't take X past 610, as intended. The user confirms the right side clamp and the head are shaped so they can't collide, so the front right area is back on the map, up to X 608.

## 5. Load, cancel, then the first cut

22 ga steel, focus -3, 100 PSI, ordinary 2 mm nozzle. Open each job with **File > Open saved job**, then **Sheet > Use the current sheet** if it says the outline differs,
then **Fit on stock**, because the sheet or the map may have changed since it was saved.

- [ ] **Shop 1 coupon** (30 mm square, 10 mm hole, about 3 s). **▶**, and **don't press the button**. The machine should show it's ready.
- [ ] Press **■** in the app. The machine should go back to idle.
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
