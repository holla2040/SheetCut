# Shop test list

Written 2026-12-28, before SheetCut had been connected to the real machine, and **worked through there the same day**. Each part has its result. Two tests were skipped, and say so.

Do the parts in order. Stop at the first thing that looks wrong and write it down. Tick as you go; add a few words under **Result**.
Commands are for Linux; on Windows use `py -3` instead of `python3`. `<ip>` is the cutter's address, as shown in xTool Studio.

**If time is short:** parts 1 to 5. That proves connect, move, snapshot, load, cancel and one cut.

## 1. Start

- [ ] Wait for Dropbox to finish syncing. Close SheetCut on the other PCs, so two of them don't write the same files.
- [x] Start SheetCut on a PC on the cutter's network and open it **on that same PC** at `http://localhost:8610`. That day the cutter's panel didn't work from any other computer; now it does.
- [x] Close xTool Studio.

Result: 2026-12-28, Windows PC at the shop. Runs on port 8610; xTool Studio not running on this PC.

## 2. Reading only: nothing moves

- [x] `python3 tools/metalfab_head.py <ip> where` prints firmware `40.70.014.00.ht2`, the lid, and the head's X, Y, Z. Compare with the machine.
- [x] Open the lid and run it again: it should say open. Close it.
- [x] In the app, right panel, **Machine control > MetalFab**: type the address, **Connect**. Air, lid and head should match the machine.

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
- [x] Do the old holes on the map sit on the holes in the photo? How far off, in mm?
- [x] **Live view** of the bed and the close-up: the other two camera buttons. Roughly how many seconds per picture? 0.8 FPS, about 1.25 s per picture, on the counter in the corner.
- [x] **Sheet > Find the holes in the sheet.** Does it find the real holes? The first version, on 2026-12-28, wasn't even close: slats and the shiny tray show through the holes, as bright as the sheet. Rewritten the same day to look inside the outline you set. Used all day on 2026-12-28 and good enough.
- [x] `python3 tools/metalfab_stream.py <ip>`: does the cutter send video? The channel opened and stayed silent for 10 s. It may want a request first, so it's still not known.

Result: the 11:13 snapshot worked. The arm is out of the way and the front right area is visible up to the right edge of the photo. The sheet runs past that edge; the user says its corner is in the clamp.
  Old holes, measured in that snapshot: against the map they sit 0 to 0.5 mm left near X 325, 1 to 1.7 mm left near X 480, and 2 to 2.8 mm left near X 590. Front to back they're from 0.4 mm forward to 1.1 mm back. The gap grows across the bed, so it's distortion in the photo and not a moved sheet; the user agrees. The user confirmed in the live close-up that the map's lines sit on the real holes, so the map is right and the sheet hasn't moved. A correction fitted to 14 holes at known positions (scale -0.74 %, shift -0.5, -0.4 mm) brings that same photo to within 0.5 mm of the map, 0.8 mm at worst. Not yet checked on a new snapshot. The live close-up works on the real cutter, after a reload and Connect. The user pushed the head by hand to the front right, raised: it read X 615.46, Y 540.44. Jogging 1 mm at a time, SheetCut won't take X past 610, as intended. The user confirms the right side clamp and the head are shaped so they can't collide, so the front right area is back on the map, up to X 608.

## 5. Load, cancel, then the first cut

22ga steel, focus -3, 100 PSI, ordinary 2 mm nozzle. Open each job with **File > Open saved job**,
then **Fit on stock**, because the sheet or the map may have changed since it was saved.

- [x] **Shop 1 coupon** (30 mm square, 10 mm hole, about 3 s). **▶**, and **don't press the button**. The machine should show it's ready.
- [x] Press **■** in the app. The machine should go back to idle.
- [x] Load it again and press the button on the machine. **First cut from a file SheetCut made.** Clean? Size by calipers?
- [x] The cut shows up on the map by itself, and under **Sheet > Cuts on this sheet**. Add how it came out.
- [x] Load it once more without moving it. It must refuse, because that metal is gone.

Result: 2026-12-28. Loading and cancelling both work, per the user. The first try at a cut stopped after a second with E104, because the height sensor wasn't calibrated. SheetCut can calibrate it now, and won't load a job without it. After calibrating, a 25 mm square with a 10 mm hole ran for 4 s and finished with no alarm. Shop 1 coupon then cut in 5 s. By calipers: 29.92 x 29.97 mm for the 30 mm square, 9.95 mm for the 10 mm hole. Both came out slightly small, so the 0.084 mm kerf isn't to blame: a wrong kerf makes one bigger and the other smaller. The edges look perfect, per the user. The cut went on the sheet's record by itself. Loading it again on the same spot was refused.

## 6. Better cuts, never tried on metal

- [x] **Shop 2 lead-in and lead-out** (one plate, 114 x 40 mm, about 9 s). Three 30 mm holes, left to right: today's straight 1 mm lead-in; curved 3 mm; curved 3 mm with a 1.5 mm lead-out.
  Feel each hole's edge where the cut starts. Which one has the smallest mark?
- [x] **Shop 3 shared lines** (four 25 mm squares, about 7 s). Do all four come out whole, clean on the shared sides, and 25.0 mm?
- [x] **Shop 4 loose pieces** (six 22 mm squares with holes, about 18 s). Watch the head between cuts. Does it lift by itself? Does it go round pieces that are already loose? Does anything tip up?

Result: Shop 2 took 12 s, no alarm. The straight 1 mm lead-in left no dross. Both curved 3 mm ones left a bit of dross where the circle starts, the same with and without the 1.5 mm lead-out. Keep the straight 1 mm lead-in and no lead-out.

Shop 3: all four squares came out whole and clean, within 0.05 mm of 25 mm.

Shop 4: the head went round the loose pieces and nothing tipped.

## 7. If things go wrong on purpose

- [x] Change the air by more than 5 PSI and press Load. It must refuse.
- Skipped: With a job loaded and waiting, close SheetCut. The job should come off the machine. **On Windows this is untested, so look at the machine.**
- Skipped: During a cut, unplug the PC's network for a few seconds. The cut should carry on, and the app should pick it up again.

Result: with the air at 85 PSI and a job that wants 100, it refused and sent nothing. The refusal showed only as a small line in Machine control, and it was missed. Now ▶ is gray and the pressure blinks red while the air is off; seen working at 85 PSI.

Closing the browser with a job waiting now takes the job off the machine; seen working. Closing the SheetCut program itself was skipped: only the browser gets closed.

## Added later the same day

- [x] **Cancel in the middle of a cut.** Result: ■ stopped the machine partway through a 58-shape job.
- [x] **Too much air.** Result: at 108.5 PSI, with a job that wants 100, ▶ was gray and the pressure blinked red. Both cleared when it came back down.
- [x] **Overcut, 1 mm.** Result: two 25 mm squares with 10 mm holes, one with overcut and one without. Both look fine; the difference is too small to see.
- [x] **Tabs.** Result: two tabs of 0.5 mm on a part. They work fine.

## 18ga steel, tuned 2026-12-29

Bare steel, measured at 0.047in (1.19mm). Air, ordinary 2 mm nozzle, 100 PSI, height 0.3 mm, 100 % power.

| Speed | Focus | Kerf |
|---|---|---|
| **70 mm/s** | **-2** | **0.11 mm** |

- **Speed,** at focus -3: 50, 70, 90, 110 and 130 mm/s all cut through. 70 was cleanest, and 130 was close.
- **Focus,** at 70 mm/s: -2 was cleanest, with a light ridge and no real dross. -3 was close, and -4 was worse. -1 looked very bad, but it was cut in the bad spot below, so that result isn't certain.
- **Size:** a 25.40 x 47.00 mm coupon measured 25.38 x 47.01 mm. Its 6.35 mm hole read 6.27 mm.
- **Where you cut matters.** The four pieces cut at the clamped end of the sheet came out rough, two of them on one side only. The final settings were rough there too, and much cleaner in the middle of the sheet. The clamp or a slat close to the cut may be the cause; neither is proven. Keep test pieces about 50 mm from the clamp and 9 mm or more from a slat.

## 16ga steel, tuned 2026-12-29

Bare steel, measured at 0.0585in (1.49mm). **Oxygen**, 8.7 PSI wanted, DL 1 mm nozzle with the 20 mm extension tube, height 0.6 mm, 100 % power, 4 mm lead-in.

| Speed | Focus | Corner power | Kerf | Pierce |
|---|---|---|---|---|
| **60 mm/s** | **-5** | **60 %** | **0.35 mm** | 300 ms at 6 mm, 100 %, 55 % duty, 500 Hz, then 200 ms wait |

Speed, focus, height, gas and pierce started from xTool's row for 2 mm steel.

- **Air never got clean.** Ordinary 2 mm nozzle, 100 PSI, height 0.3 mm: 15 to 80 mm/s at focus -3, then 35 mm/s at -4 and -5. Every piece had dross and specks. The best was focus -4 or -5 at 35 mm/s.
- **SaveGas 4 mm nozzle: don't use it.** The head pushed down on the sheet and knocked the focus out of place. Why isn't known.
- **Oxygen at full power** gave smooth edges and dross that came off with a fingernail, except for a big lump between two slots and more at the corner beside them.
- **Corner power** fixed most of that. 60 % was best, 40 % also cut through, and 25 % left the corners and slots joined.
- **Speed,** at 60 % corner power: 70 mm/s dropped out but was no cleaner than 60. 80 was still slightly joined, and 90 didn't come out.
- **Size:** a 28 x 50 mm sample measured 28.03 x 49.91 mm. Its 12.7 and 6.35 mm holes read 12.56 and 6.33 mm.
- **Pressure** read about 10 to 11 PSI with the valve closed, and about 7 with it open.
- The beam's centering in the DL nozzle wasn't checked.

## 14ga steel, tuned 2026-12-30

Measured at 0.079in (2.00mm). **Oxygen**, 8.7 PSI wanted, DL 1 mm nozzle with the 20 mm extension tube, height 0.6 mm, 100 % power, 4 mm lead-in.

| Speed | Focus | Corner power | Kerf | Pierce |
|---|---|---|---|---|
| **60 mm/s** | **-6** | **60 %** | **0.35 mm** | 300 ms at 6 mm, 100 %, 55 % duty, 500 Hz, then 200 ms wait |

Started from xTool's row for 2 mm steel, with corner power and kerf from 16ga. Every piece was a 28 mm square with a 12.7 mm hole, cut from flat-topped scraps with folded sides.

- **Speed,** at focus -5: 60 mm/s was mostly clean, with a few specks that came off with a fingernail. 50 left a rough, uneven edge. 70 didn't cut through.
- **Focus,** at 60 mm/s: -6 was cleanest, smooth over the whole edge. -4 and -5 were not as good. -7 wasn't tried.
- **Speed again,** at focus -6 with plain squares: 60 beat 55 and 65. The little dross at the corners comes right off with a scraper.
- **Corner power** stayed at 60 %. Other values weren't tried.
- **Marks skew the test.** Slots cut in the edge to tell pieces apart collected dross, and so did single-line slits. Cut plain squares one at a time and write the setting on each.
- **Size:** the 28 mm square measured 27.92 mm and its 12.7 mm hole 12.6 mm. The outside alone gives a kerf of 0.43 mm and the hole 0.25 mm. They average 0.34, so 0.35 stayed.
- **Pressure** read 8.1 to 11 PSI during the cuts.

## 11ga steel, tuned 2026-12-30

Measured at 0.1165in (2.96mm), called 0.118in (3.00mm). **Oxygen**, 5 PSI while it flows, DL 1 mm nozzle with the 20 mm extension tube, height 0.7 mm, 100 % power, 4 mm lead-in.

| Speed | Focus | Corner power | Kerf | Pierce |
|---|---|---|---|---|
| **35 mm/s** | **-5** | **60 %** | **0.41 mm** | 800 ms at 6 mm, 100 %, 80 % duty, 3000 Hz, then 200 ms wait |

Every piece was a plain 28 mm square with a 12.7 mm hole, cut one at a time.

- **Speed,** at focus -6: 35 mm/s was cleanest. 40 and 45 cut through but weren't as good. Nothing slower was tried. The labels saved with these three cuts say -7, but the dial was at -6.
- **Focus,** at 35 mm/s: -5 was best, with -4 almost the same. -7 was okay and -8 was jagged. -3 cut, but wasn't judged.
- **Oxygen pressure made the biggest difference.** At 9.3 to 11.6 PSI during the cut, the edge had sawtooth ridges, worst at the bottom. At 6.8 to 8.6 they were much smaller. At 4.4 to 6.2 there was no dross at all and the sides were superb.
- **Set the pressure with the gas flowing.** It reads 1.5 to 2 PSI higher once the valve shuts.
- **Size:** with kerf at 0.35, the 28 mm square measured 27.87 mm both ways and its 12.7 mm hole 12.7 mm. The outside alone gives a kerf of 0.48 mm and the hole 0.35 mm. They average 0.41, which is now set but hasn't been cut yet.

## 5/16 (8 mm) steel, cut once on 2026-12-30

Measured at 0.307in (7.80mm). **Oxygen**, 8.7 PSI wanted, DL 1.2 mm nozzle with the 20 mm extension tube, height 0.8 mm, 100 % power, 4 mm lead-in. These are xTool's numbers for 8 mm steel at 800 W. Speed, focus and pressure weren't tuned.

| Speed | Focus | Corner power | Kerf | Pierce |
|---|---|---|---|---|
| 10 mm/s | -7 | off | 0.70 mm | 5000 ms at 20 mm, 95 % duty, 3000 Hz, 500 ms wait; then 4000 ms at 6 mm, 90 % duty, 1500 Hz, 500 ms wait |

- **It cut through** and came out fairly clean, with one big lump of dross at the end of the cut. A lead-out may help; it wasn't tried.
- **Size:** with kerf at 0.5, the 28 mm square measured 27.63 x 27.49 mm and its 12.7 mm hole 12.6 mm. The outside alone gives a kerf of 0.94 mm and the hole 0.40 mm. 0.70 was picked between them and hasn't been cut yet.
- **Pressure** read 8.1 to 9.9 PSI.

## Leave for another day

Slow start (it needs thicker metal and a new material), test-piece sets, and the tutorial.

## If the app can't load

The command-line loader made every cut on 2026-12-27 and doesn't use the new code:

    python3 tools/metalfab_load.py <ip> "jobs/Shop 1 coupon.gcode.txt" --test             # load, then cancel
    python3 tools/metalfab_load.py <ip> "jobs/Shop 1 coupon.gcode.txt" --cut --psi 100    # load, then you press the button

It uses the position saved in the file and doesn't check the map, so check the spot by eye. It doesn't record the cut on the sheet either.

## Phone (not tried yet)

How it works is in the [phone guide](phone.md). On the PC, pick **MetalFab** first.

- [ ] Open SheetCut on the phone. Does it say **MetalFab** in green at the top, in the middle, without you connecting it?
- [ ] Jog 5 mm each way. Does **Position** follow?
- [ ] Tap the house, then press the blue button on the machine. Does the head go home?
- [ ] Touch and hold, then **Move to here**. Does the red dot land there?
- [ ] Tap the crosshair, then tap solid metal. Does it calibrate there and turn green?
- [ ] Take a bed snapshot, then **Zoom to sheet**.
- [ ] **▶** on the phone, don't press the button, then **■**. Does the machine go back to idle?
- [ ] On scrap: load, press the button. Do the run time and time remaining match the cut? Then **⏸**. Do the laser and gas stop? Does the button on the machine carry on, or end the job?
