# SheetCut on your phone

Stand at the machine and run it from your phone: move the head, calibrate, load, pause and stop. You draw on the PC as usual.

![The phone page, before a cut and during one](images/phone.jpg)

*Left: ready to load. Right: during a cut. Both are on Emulated.*

**Not tried on the real cutter yet.** Keep a hand near the machine's own stop the first time, and work through the phone part of the [shop test list](shop-test.md).

## Open it

1. Start SheetCut on the PC and leave it running.
2. On the phone, on the same Wi-Fi, scan the code that the phone button on the PC shows (top bar, right of **Fit to sheet**). Or type the address under it, such as `http://192.168.0.10:8610`. Any click, or Escape, closes it. If Windows asks, allow Python on private networks.
3. Touch the screen. The page goes full screen, if the browser allows it. After you leave full screen, double-tap anywhere that isn't a button to go back.

There's no login and nothing to pair. A phone gets its own page by itself. For the PC's page, pick **Desktop site** in the phone browser's menu; that page has a drawing of its own.

## The phone and the PC together

- **Both work at any time,** on the same job and the same cutter. There's nothing to send or hand over.
- **The job is the drawing that's open on the PC that runs SheetCut,** at `http://localhost:8610`. A change there shows on the phone a moment later. ▶ is off while a change is being checked, or if the drawing can't be cut.
- **MetalFab or Emulated is picked on the PC,** under **Machine control**. The phone follows, and shows which one at the top, in the middle.
- **It connects by itself.** Emulated is always connected. If the real cutter doesn't answer, the bottom line counts down 10 seconds and it tries again. The cutter's address is typed on the PC.
- The cutter does one thing at a time, so a second move waits for the first.

## What's on the screen

**The bed** shows the photo, the sheet in blue, old cuts in gray, Keep out areas in red, and the job in orange. Lines turn green as they're cut. Two fingers zoom, one finger moves the picture, and a double tap shows the whole bed again.

**The table:**

| | | |
|---|---|---|
| **Focus** to set by hand | **Air** the job wants | **Nozzle** to fit |
| **Air** now | **Lid** | **Position** of the head |
| **Run time**, counting up | **Remaining** | **Total**, estimated |

The third row shows only while a job is loaded or running. Air is red when it's more than 5 PSI off. Position is blank during a cut, because the cutter isn't asked for it then. On the picture, the red dot in a white ring is the laser, also hidden during a cut, and the yellow plus is where the height sensor was last calibrated.

**The buttons:**

| Button | What it does |
|---|---|
| House, top left | Homes the head, after you press the blue button on the machine |
| P, top right | Parks the head: up, then straight to the back. It takes no photo |
| Camera | Parks the head and takes a new bed photo |
| Arrows | Move the head by one step |
| **Step** | Hold it, slide to a distance, let go |
| Blue dashed square | Zooms to the sheet |
| Crosshair | Calibrates the height sensor. Gray: not done. Green: done. Red: the last try failed |
| ▶ | Loads the job |
| Round button | Emulated only: the pretend button on the machine. Its ring is blue when it's waiting for a press |
| ⏸ | Pauses the cut |
| ■ | Cancels the job, or stops a move after the part it's on |

**The bottom line** says what's happening, and why something didn't work.

## Cut a job

1. Set the focus, air and nozzle by hand to match the top row.
2. **Calibrate:** tap the crosshair, then tap solid metal. The head goes there and calibrates. You can slide your finger before letting go: the plus is green over metal, and red near a hole or an edge. Tap the crosshair again to cancel.
3. Tap **▶**. The job loads right away.
4. Press the button on the machine. **The phone can't start a real cut, or carry on after a pause.** Only the machine's button does.

To move the head to a spot, touch and hold it, slide to adjust, let go, then tap **Move to here**.

## Safety

- **■ is not an emergency stop.** It works over the network. For an emergency, use the stop on the machine.
- Anyone on your network can open this page and move the head, load a job or stop one. The link isn't encrypted, so use it only on a network you trust.
- The head won't move with the lid open, during a job or while there's an alarm.

## If something's wrong

| You see | Do this |
|---|---|
| The page doesn't open | Check that SheetCut is running and the phone is on the same Wi-Fi. If it was started with `--host 127.0.0.1`, phones can't open it |
| **No connection to the machine** | Check that the cutter is on. It keeps trying by itself |
| **Ready. No job on the PC yet** | Draw something in the browser on the PC that runs SheetCut |
| ▶ is dim | Calibrate, set the air, close the lid, push the drawer in, or look at the bottom line |
