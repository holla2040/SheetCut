# MetalFab CNC cutter: characterization log

Started 2026-12-27. Machine: MetalFab CNC Cutter with 800 W welder source. xTool device code **HJ003**.
Versions: xTool Studio 1.9.11, HJ003 extension 1.5.31. Live reads on 2026-12-27 used GET requests only (section 6).

Confidence tags:

- **[tested]** reproduced by experiment
- **[live]** reported by this machine over the network
- **[read]** from Studio's files, logs and saved jobs on this PC
- **[external]** reported by someone else's project, not checked here
- **[guess]** inference

## 1. What runs the machine

| Layer | What it is | Confidence |
|---|---|---|
| PC software | xTool Studio; it also makes the toolpaths | [read] |
| Machine computer | Rockchip RK3568 | [live]; Linux and its main program `laserservice` are [external] (1) |
| Motion controller | Separate GD470 microcontroller board | [live]; that it also drives laser enable, PWM and analog power is [external] (1) |
| Z axis | Its own GD470 board | [live] |
| Other boards | FPGA (PLG12G), user-interface board (GD330) | [live] |
| Link to welder | RS-485, 115200 baud, on the `EX-CTRL` cable | [external] (1) |

### Is it Klipper?

**Not established.** Studio's time estimates behave like Klipper's motion planner: square corner velocity, accel-to-decel at half of
accel, input shapers. No evidence was found of Klipper itself on the machine.

## 2. Motion constants

From Studio's own job-time estimate.

| Setting | Value | Confidence |
|---|---|---|
| Acceleration, X and Y | 1000 mm/s² | [tested] in Studio's estimate |
| Accel-to-decel | 500 mm/s² | [tested] in Studio's estimate |
| Max velocity | 600 mm/s | [tested] in Studio's estimate |
| Square corner velocity | 5 mm/s | [tested] in Studio's estimate |
| Input shaper | on, 28.2 Hz and 49.4 Hz, damping 0.1 (probably X, then Y) | [read] |
| Leapfrog (lift-over travel) | on | [read] |
| Cutting speed range in the UI | 1 to 400 mm/s, default 60 | [read] |
| Rapid speed in generated jobs | 160 mm/s (`F9600`) | [read] |
| Work area | 610 x 610 mm | [read] |

"[tested] in Studio's estimate" means sample jobs timed with Studio's estimator matched these values. **The machine's live
values are still unread.** The machine's vibration compensation routine measures its own shaper values.

Ignore `accel 3200`, `vectorAccel 420/800`, `bitmapAccel 3200/3600` in the extension and G-code header. The same
numbers appear in the P2, P2S and P3 extensions.

### Consequences for cutting

- Distance to reach speed is v²/2000 (mm, mm/s): 60 mm/s = 1.8 mm, 100 = 5 mm, 200 = 20 mm, 250 = 31 mm.
- Peak speed on a segment that starts and ends near rest is about √(500 x length). 10 mm = 71 mm/s, 50 mm = 158 mm/s.
- Every sharp 90° corner drops to about 5 mm/s.

### How the numbers were found

Taken from Studio's job-time estimator, then checked by timing small sample jobs with it. The differences fit the table.

## 3. G-code dialect

Studio writes the job to `%APPDATA%\xTool Studio\atomm\preview\<id>\HJ003\task\gcode.txt`, next to `manifest.json`
(the settings that produced it) and `border.txt` (the framing path). The extension also has an export-G-code
function. [read]

### Cut move, compared with the saved job settings [read]

```
G0 X356.6596 Y304.3888 F9600                      rapid, mm and mm/min
G200.3 A1                                         once before the first cut
G200.4 S1 D0.50                                   before each contour; D = follow height in mm
G1 X356.6219 Y304.2655 S1000 F15060 H3000 E1000   first cut move
G1 X356.5981 Y304.1627                            the rest are bare coordinates
```

| Field | Meaning | Evidence |
|---|---|---|
| `S` | power, per mille (1000 = 100 %) | manifest power 1000, UI 100 % |
| `F` | speed, mm/min | 15060 = 251 mm/s in the UI |
| `H` | pulse frequency, Hz | 3000 in both |
| `E` | duty cycle, per mille | manifest dutyCycle 1000, UI 100 % |
| `G200.4 D` | auto-follow height, mm | UI follow height 0.5 |

### Other codes

| Code | Meaning | Confidence |
|---|---|---|
| `M110 X1Y1` | motor enable | [read] comment in the template |
| `G200.5 T0 Z0 F…` | move Z to 0 | [read] comment in the template |
| `G200.3 A1` / `A0` | capacitive follow on / off | [guess] |
| `G201.1 T0 …` / `T1 …` | load frequency curve / duty-cycle curve | [read] |
| `G106 P1` | after each contour when curves are used | [read]; effect unknown |
| `G198 P<n> "<M-code>"` | wraps an accessory command | [read]; meaning of P unknown |
| `M9033`, `M9039` | purifier commands | [external] (2) |
| `M9064` | duct fan gear | [external] (2) |
| `M9043`, `M9401` | accessory commands, unknown | |

**Focus position and gas pressure were not visible in the job G-code, and Studio sent no command for either** when cutting on
2026-12-27 (section 7). Its pre-cut screen shows the wanted values and a picture of the focus dial. So the operator appears to
set both by hand. Studio does read the actual gas pressure back. [read]

### Inefficiency seen in a real job

A 100 x 93 mm part with 147 contours became 40,134 `G1` lines (993 KB), with points about 0.1 mm apart. Curves are
flattened almost everywhere, but one contour was cut with a real arc:

```
G2 X310.3830 Y366.8088 I0.1833 J-0.2366 K0 S1000 F15060 H3000 E1000
```

So the dialect includes `G2` cutting arcs (`I`/`J` centre offsets), and Studio rarely uses them. A custom generator could
send true arcs and make much smaller files. Not yet tested on the machine.

## 4. Network interface

Protocol V2 is in use on this machine. [read, from Studio's logs]

- TLS WebSocket on port 28900, three channels: `instruction`, `file_stream`, `media_stream`. [external] (2)
- JSON requests in a CRC-checked binary frame. [external] (2)
- Upload job: send `tmp.gcode`, then `PUT /v1/processing/upload/config`. Studio's logs show the same calls. [read]
- `autoStart: 0` is in the documented upload config, so an upload does not start the job by itself. [external] (2)

Useful calls [read]:

| Purpose | Call |
|---|---|
| Machine info, configs, status, statistics | `GET /v1/device/machineInfo`, `configs`, `runtime-infos`, `statistics` |
| Head position | `GET /v1/peripheral/param?type=laser_head`, `action: get_coord` |
| Move or home head | `PUT /v1/peripheral/param?type=laser_head`, `go_to`, `go_home`, `go_home_z` |
| Job control | `PUT /v1/processing/state`, `action` = start / pause / stop |
| Job progress | `GET /v1/processing/progress` |
| Gas, focus, red dot | `/v1/weld` |
| Gas on or off, without a job | `PUT /v1/weld`, `{type: set_weld_gas, gas: 1}` for on, `gas: 0` for off. Seen in Studio's log when its **Gas control** was used on 2026-12-29. SheetCut's **Open gas valve** button sends it |
| Single laser pulse | `PUT /v1/peripheral/param?type=laser_head`, `{action: laser_ctrl, power: '300', duty: '500', frq: '3000', time: '200'}`: 30 %, 50 % duty, 3000 Hz, 200 ms. From Studio's log for **Welding gun light position correction** on 2026-12-29. **It fires the laser at once, with no press of the machine's button. SheetCut must never send it** |
| Capacitive head temperature | `GET /v1/peripheral/param?type=cap_head` |
| Vibration compensation | `POST /v1/vibration` (the machine shakes for minutes) |
| Camera | `/v1/camera/snap`, `/v1/camera/flash` (calibration data) |

### Keep it on a private network

Studio uses port 28900. The cutter also answers on FTP, SSH and Telnet, which are remote-login services on a machine that controls a
laser. Keep it off guest or public Wi-Fi, and never forward its ports from the router. [live]

### Studio's log

Studio logs each request and its reply in
`%APPDATA%\xTool Studio\logs\<date>\main.log` (search for `streamRequest`). The G-code is not in the log; copy it from the
`preview` folder (section 3) **before closing Studio, which empties that folder**. [read]

In the 2026-12-26 log a job was uploaded and **no gas or focus command was sent**. Studio also ran a height-sensor calibration
(`type: calibration, action: start`) that day, yet the flag read "no" on 2026-12-27. [read]

### Live motion settings: not available this way

`/v1/motion_control/paramter` was reported to exist on HJ003, but this machine answers `code 10, device not support`.
[live] The estimator values in section 2 are therefore still unconfirmed on the real machine. Next option: poll
`get_coord` quickly during a framing pass and work out acceleration from the positions.

## 5. Open questions

1. What are the machine's real acceleration and corner speed? (No direct read; must be measured.)
2. Confirm at the machine that focus (dial) and gas pressure (regulator) are manual only. Studio sent neither (section 7).
3. Do `G2`/`G3` arcs run smoother than 0.1 mm segments? (Studio emits `G2`; `G3` not seen.)
4. What do `G198 P<n>`, `G106 P1`, `M9043` and `M9401` do?
5. Does corner speed on the machine match 5 mm/s? Check by timing a long zigzag.
6. What do `C1` and `I800` in the pierce command `G200.1` mean? (Section 8.)

## 6. Live readings, 2026-12-27

Script: `tools/metalfab_read.py` (GET only). Raw reply, identifiers hidden: `docs/reference/metalfab-live-2026-12-27.json`.
Login needed no pairing button on this firmware.

| Item | Value |
|---|---|
| Firmware package | 40.70.014.00.ht2, built 2026-06-26 |
| Motion board firmware | 40.70.010.2125.01.B03 |
| Z board firmware | 40.70.014.2225.01.B02 |
| Welder firmware | 40.71.002.2425.01.B03 |
| Laser | 800 W, 1080 nm, connected |
| State | idle, no alarms |
| Jobs run | 35 from the PC, 0 offline; 2158 s (36 min) working, 93000 s (26 h) powered |
| Head position at idle | X 610.0, Y 0.0, Z about 0 |
| Height sensor calibrated | **no** (`is_cap_calibration: false` and `is_calibration: no`) |
| Height sensor temperature | 17 (presumably °C) |
| Vibration flag | `is_vibration: true` (meaning not confirmed) |
| Weld focus | 0.0; factory value 1.0 |
| Red dot offset | 0.00 |
| Flame alarm | off |

The height-sensor flag doesn't last. It was true after a calibration on 2026-12-26, false on 2026-12-27, false again on 2026-12-28 before calibrating, and true after. [read]
It probably clears when the machine is switched off, but that wasn't tested by itself. See section 13.

## 7. Recorded session, 2026-12-27: two 30 x 30 mm squares

Studio log and second job's settings: `captures/2026-12-27-square/` (the log contains the
machine's serial number and network address, so don't share it as is). Times are from the log. [read]

| Time | Step |
|---|---|
| 14:42:45 | Studio connects, parks the head, takes 2 camera photos |
| 14:43:30 | Camera refreshed again |
| 14:43:42 to 14:43:59 | Height-sensor calibration: 17 s, success, result 98 |
| 14:45:28 | Process clicked, first square; G-code generated in about 2 s |
| 14:45:56 | Start clicked; 993-byte job uploaded in about 1 s |
| 14:46:20.9 | Button pressed on the machine |
| 14:46:25.3 | Finished, **4.2 s after the work-started event** (Studio estimated 7 s) |
| 14:48:18 | Camera refreshed |
| 14:48:51 | Process clicked, second square, with a 1 mm inside lead-in |
| 14:49:02 | Start clicked; 1041-byte job uploaded |
| 14:49:22.6 | Button pressed on the machine |
| 14:49:28.6 | Finished, 5.8 s after the work-started event |

About 10 s of machine work in a session of 6 min 43 s (connection to second finish).

### Settings used

Steel 22 ga, power 100 %, 251 mm/s, 3000 Hz, duty 100 %, follow height 0.5 mm, 2 mm single nozzle, focus -8, air.
Piercing, slow start, kerf and overcut were all off.

- **Speed is limited by the part size.** With the estimator's constants a 30 mm side peaks near 120 mm/s, so 251 is never reached. [guess]
- **Pressure:** the preset asks for 800 kPa (116 PSI). Studio read 109.9 to 111.4 PSI and raised `SHIELDING_GAS VALUE_LOW` as a
  warning. The job still ran.

### Sequence a replacement sender would follow

1. `PUT /v1/filetransfer/upload`: `tmp.gcode`, filetype 1, size and MD5 (`digesttype` 1).
2. `PUT /v1/processing/upload/config`: task ID, `fileType: txt`, `cap_alarm_temp: 65`, `cap_alarm_up_temp: 0.6`. The 2026-12-26 job
   used 80 and 0.8; what selects them is unknown.
3. The machine replies `workReady`, then `WORK_PREPARED`.
4. **The operator presses the button on the machine.** Studio sent no start command.
5. The machine reports `WORK_STARTED`, then `WORK_FINISHED`.

### Where the time goes in Studio

- Drawing a square of a set size: pick the tool, drag any size, then type width and height.
- Lead-in is in the Applications panel, not with the cut settings, and was generated as a separate step.
- Every job passes through a pre-cut page, a ready page and a completion page with publish and share prompts.
- Camera refresh parks the head first and takes about 5 s.

### Project file format (`.xs`) [read]

From `docs/reference/30x30x22ga-1mm-leadin.xs`, saved 2026-12-27. It is a zip of plain JSON and holds **no G-code**.

| File inside | Contents |
|---|---|
| `canvases/<id>/displays-0.json` | shapes: type, X/Y, width, height, in mm |
| `devices/device-HJ003-1.json` | material, gas, pressure (kPa), focus, nozzle, cut settings, lead-ins (`tangentLineData`) |
| `profiles.json` | default cut settings; the device file's `overrides` replace them (default 10 % and 60 mm/s, override 100 % and 251 mm/s) |

Lead-in start and end points are relative to the shape's top-left corner. Here the 1 mm lead-in runs from (15, 1) to (15, 0): the middle of
the top edge, entering from inside. A separate program could read these files, and possibly write them (not tried).

### The complete G-code for a square

The second cut's file was rebuilt from a recreated job plus that cut's own coordinates and timestamp. Its MD5 matches the one Studio
logged for the upload (`60dfffe0f43f94db12c7f6968cf1f65a`, 1041 bytes). So Studio uploads `gcode.txt` unchanged, comments and
Windows line endings included. [tested]

- `captures/2026-12-27-square/job2-gcode-verified.txt`: the file the cutter ran
- `captures/2026-12-27-square/recreated/`: the recreated job (generated; not known to have been cut), with settings and framing path

The part that cuts, after the header of accessory commands:

```
G17                                               arc plane
G0 X472.2072 Y251.8394 F9600                      rapid to lead-in start, inside the square
G200.3 A1                                         height follow on
G200.4 S1 D0.50                                   follow height 0.5 mm
G1 X472.2072 Y250.8400 S1000 F15060 H3000 E1000   1 mm lead-in, laser on
G1 X457.2075 Y250.8400                            around the square, ending at the lead-in point
G1 X457.2075 Y280.8400
G1 X487.2075 Y280.8400
G1 X487.2075 Y250.8400
G1 X472.2072 Y250.8400
G200.5 T0 Z0 F6000                                raise Z to 0
G200.3 A0                                         height follow off
G0 Y230.840 F9600                                 move 20 mm clear of the part
G4 P0.1                                           end
```

- There is no separate laser-on or laser-off command here. Power is the `S` value on `G1`; `G0` moves carry none. Tabs switch
  the laser off mid-cut with `E0` (section 8).
- There is no pierce step or dwell. The cut starts moving at once, because piercing was off.
- Framing (`border.txt`) traces the outline with `S0` at `F6000` (100 mm/s) and never turns height follow on.

The first cut (no lead-in, 993 bytes, MD5 `dcf21eedda7f78825af5fa7279846334`) was not rebuilt.

## 8. What each cut option does to the G-code

Same 30 mm square each time, one option changed, compared with the unchanged version. Generated only, never sent to the cutter.
Files: `captures/2026-12-27-options/<time>-<hash>/`. [read]

| Capture | Option | Effect on G-code |
|---|---|---|
| 150203 | none (baseline, 1 mm lead-in) | |
| 150537 | Duty cycle 73 % | `E730` |
| 150626 | Frequency 2300 Hz | `H2300` |
| 150723 | Overcut 0.7 mm, with lead-in | **none; ignored** |
| 151913 | Overcut 0.7 mm, no lead-in | one extra move, 0.7 mm past the start point |
| 150837 | Kerf offset 0.12 mm outward | each side moves out 0.12 mm (path 30.24 mm); **lead-in dropped**, starts on a corner; framing path unchanged |
| 151223 | Tabs, 2 | two 0.5 mm gaps, centred on opposite corners |
| 151621 | Pierce, level 1 | three lines before the cut (below) |
| 151714 | Pierce, levels 1 and 2 | the same three lines again with level 2's values |
| 151755 | Soft-Start 6 mm, 7 mm/s, height 4.5, with lead-in | **only the 1 mm lead-in** is slowed and raised |
| 151840 | Soft-Start, no lead-in | **none; ignored** (the settings file says off although the switch was on) |

Fly-cut was greyed out and not tested.

### Pierce

Set to power 91 %, 137 ms, height 3 mm, duty 83 %, 210 Hz, delay 460 ms. It sits between `G200.3 A1` and the normal `G200.4`:

```
G200.4 S1 D3.00                          go to pierce height
G200.1 S830 F210 W910 T137 C1 I800       fire: S duty, F frequency, W power, T time in ms
G4 P460                                  wait, ms
```

**The letters differ from `G1`.** In `G200.1`, `S` is duty, `F` is frequency and `W` is power. In `G1`, `S` is power, `F` is speed,
`H` is frequency and `E` is duty. `C1 I800` is fixed text in one of the generator's two templates for this command, so it isn't
taken from the 800 kPa pressure setting. Its meaning is unknown.

### Tab

```
G1 X455.4663 Y312.7640                             cut up to the gap
G1 X455.4663 Y312.7640 E0                          duty 0, laser off
G1 X455.4663 Y313.0141                             cross the gap at cutting height
G1 X455.7162 Y313.0141
G0 X455.7162 Y313.0141 F9600
G1 X485.4663 Y313.0141 S1000 F15060 H3000 E1000    all values restated, laser on
```

### Soft-Start

```
G200.4 S1 D4.50                                    soft-start height
G1 X470.4660 Y283.0141 S1000 F420 H3000 E1000      lead-in at 7 mm/s
G200.4 S1 D0.50                                    normal height
G1 X455.4663 Y283.0141 F15060                      full speed
```

### Studio traps to avoid in a replacement

1. Overcut is silently ignored when there is a lead-in.
2. Kerf offset silently removes the lead-in, though the canvas still shows it.
3. Soft-Start needs a lead-in and only covers its length.
4. Automatic tabs landed on corners.
5. The preview did not show the tabs.

## 9. Cameras

From reading Studio's code, logs and saved images, then **tested live on 2026-12-27: both cameras work from our own code.**

```
python tools/metalfab_snap.py <ip> main captures/some-folder
python tools/metalfab_snap.py <ip> deep captures/some-folder
```

The tool only logs in, checks the cutter is idle or asleep, takes one photo and downloads it. It works while Studio is open. [tested]
First photos: `captures/2026-12-27-camera/`.

| | Whole bed | Close-up |
|---|---|---|
| Name in `GET /v1/camera/snap` | `main` [read, in logs] | `deep` [tested] |
| Stream number for exposure | `0` | `1` |
| Raw photo | 4656 x 3496, about 2.5 MB | 2592 x 1944, about 0.6 MB [tested] |
| Covers | the bed, partly hidden by the gantry unless the head is moved away | about 220 x 165 mm near the head [measured]; Studio uses 160 x 132 mm of it |
| Calibration file | `global_calib.json` | `local_calib.json` (not seen) |

- **Take a still:** `GET /v1/camera/snap` with `params {name: 'main'}` or `{name: 'deep'}`. The reply gives a filename such as `/tmp/main_<n>.jpg`.
- **Fetch it:** `PUT /v1/filetransfer/download` with `{channel, digesttype: 1, filename, filetype: 5, packetsize: 1048576}`, read it over the
  `file_stream` channel, check the MD5, then `PUT /v1/filetransfer/finish`.
- **Lights** (`fill_light`, `set_bri`, `idx`): 0 all, 1 close-up, 2 bed inside, 3 bed outside. Studio leaves 1 off, 2 and 3 at 255.
- **Studio moves the head** before its own photos: Z to 0, then Y to 0. The snap itself does not need that.
- **Pixels to mm:** Studio merges two `main` photos under different lights and straightens them to 1525 x 1525 pixels. Bed mm = pixel / 2.5,
  origin top-left. On one cut square Y agreed, and X was about 1.2 mm off for an unknown reason. Don't rely on it for placing parts yet.

- **Studio's order for a bed photo:** head to Z 0, then Y 0 (`go_to` with `f: 9600, waitTime: 30000`); light 2 off; exposure 0 on stream 0; wait 1 s; light 3 at 255; snap;
  light 2 at 255, light 3 off; wait 0.5 s; snap; both lights back on. [read, in logs]
- **A finished move** is reported as a `CONTROLLER` / `GO_TO` message with `z` or `xy`. **The lid** is reported as `GAP` / `OPEN` or `CLOSE`, and as `gap_is_open` in
  `GET /v1/device/machineInfo`. [read, in logs]
- `tools/metalfab_head.py` and the app copy that order, at 1500 mm/min for a jog and 3000 to park. Tried on the machine on 2026-12-28.

- **Connecting woke the cutter** from sleep to idle. The head did not move. [tested]
- **Close-up scale:** about 11.7 pixels per mm, measured on the 30 mm squares, with its sides roughly in line with bed X and Y. [measured]
- **Close-up position check:** measuring from the second cut square puts the red pointer dot at about X 448.3, Y 303.4. The cutter reported
  the head at X 448.6, Y 303.6. That is within about 0.3 mm, from one hand-read photo with no lens correction. [measured]

### Placing parts on the close-up

`tools/metalfab_overlay.py` straightens a close-up photo and draws finished G-code on it, in bed mm. Example:
`captures/2026-12-27-camera/overlay-deep.svg` (pink = the job already cut, yellow = our 22 ga coupon at X505 Y270, not cut).

```
python tools/metalfab_overlay.py photo.jpg local_calib.json --head 448.6 303.6 job.gcode.txt -o overlay.svg
```

- **Calibration:** `local_calib.json` (filetype 3; `metalfab_snap.py <ip> deep-calib`) holds a 3x3 matrix, then OpenCV's 8-term lens model.
  Output is 1600 x 1320 pixels at 10 per mm. [tested]
- **Position:** the patch's top-left corner is the head position + (5, -95) mm, so X 453.6-613.6, Y 208.6-340.6 here. [read, tested]
- **Accuracy:** on the square from job 2, whose G-code we have, Y agreed to about 0.01 mm and X read about 0.2 mm high. That is one
  square, near one corner of one photo, and assumes the sheet had not moved since the cut. [measured]
- `x_offset` and `y_offset` in the file are not used by our tool; their meaning is unknown. Sheet thickness is ignored too (Studio passes it in).
- The head position is now saved beside each new photo. That addition has not been run on the cutter yet.

Still open: accuracy across the rest of the patch, and on thicker sheet.

### Bed photo error (2026-12-28)

- Against 14 holes at known positions, the straightened bed photo is 0.74 % too small around a point near the middle, and about 0.5 mm off there. That's 2 to 3 mm at the right side. [measured]
- Correcting for it leaves 0.3 mm on average and 0.8 mm at worst. All the holes were at X 276 to 608 and Y 210 to 503, so elsewhere it's an extension of the same fit. [measured]

### Homing

- The cutter reports its button as `BUTTON` / `SHOERT_PRESS` (its spelling), but the button isn't lit without a job, and a press then didn't reach SheetCut. So SheetCut loads a job with one G0 to
  where the head already is, waits until it has been started at the machine and is over, and then sends the home. The user homed the head this way on 2026-12-28. [tested]
- Studio's MetalFab module homes with `PUT /v1/peripheral/param?type=laser_head`: `{action: go_home_z, waitTime: 0}` for the head's height and `{action: go_home, waitTime: 0}` for X and Y. [read]
- A finished home is reported as `CONTROLLER` / `AXIS_HOME_FINISHED`, with `z` for the height. What it says for X and Y, and where the head ends up, hasn't been seen yet. [read]

### Nozzle names in xTool Studio

- For this machine Studio shows **Cutting nozzle** (`ordinary_nozzle`), **Double-layer nozzle** (`doublelayer_nozzle`) and **SaveGas nozzle** (`telescopic_cutting_nozzle`). A general
  list has "2mm cutting nozzle" and "3mm cutting nozzle", and a CNC cleaning nozzle is mentioned. The job file has `nozzleType: single`, `nozzleDiameter: 2`. [read]

### Head collision

- Studio's log lists a help topic called `xTool-hj003-laser-head-collision`, so the machine seems to know about collisions. How it notices one, and whether jogs stop, isn't known. The user has seen it stop in a video. [read, not tested]

### Moving the head by hand (2026-12-28)

- X and Y can easily be pushed by hand. The motors have encoders, so the position on the display keeps up. [reported by the user]
- `get_coord` follows too: after a push from X 326.43, Y 0.06 to the front right it read X 615.457, Y 540.444, Z 0. [measured]
- So the head can be placed by hand on a corner or edge and its position read over the network, with no move sent.
- X goes past 610, the limit our tools use. Where the real end of travel is hasn't been measured. A jog whose target is past 610.5 is refused, so step left first.
- The sheet's front right corner is held in a clamp. The clamp and the head are shaped so they don't collide. [reported by the user]

### The calibration board

The MetalFab comes with a printed checkerboard (dots mark the centre and corners). Squares are 15 x 15 mm, dots 5 mm (user).

- **Studio's routine** (Device settings, Calibrate the camera) [read, not run]: moves the head to the bed centre (305, 305) with Z at 70,
  takes 1 photo of the red dot and 3 + 8 close-ups at different positions, then 1 whole-bed photo with the head at Y 0. It solves both cameras and
  **overwrites `global_calib.json` and `local_calib.json` on the cutter.**
- **Backup of the current files:** `captures/calibration-backup-2026-12-27/`. The bed one is Studio's local copy, not a fresh download.
- xTool's support page gives tolerances of 1 mm for the close-up and 2 mm for the whole bed (support.xtool.com/article/2144, from a search summary).
- **Our use:** photograph the board with the current calibration first. The corners show scale and distortion error over the whole patch.
  They don't show absolute position, since we don't know exactly where the board sits; a cut square does that.

**Board test, 2026-12-27** (`captures/2026-12-27-board/`, board lying on the 22 ga sheet, 81 corners over 120 x 120 mm) [measured]:

- The board looks 0.95 % too big (X 0.82 %, Y 1.09 %). The camera is about 183 mm above its calibrated plane, so that fits a board top
  about 1.7 mm above that plane.
- With that size difference removed, corners are off by 0.12 mm on average and 0.25 mm at worst. Lens straightening is good.
- **Height matters:** each 1 mm of height error shifts points by about 0.55 % of their distance from the camera centre (patch 81, 72 mm;
  so head + (86, -23) mm). That is about 0.44 mm at 80 mm out.
- **Calibrated height:** the board is 3 mm thick (user) on 0.76 mm sheet, so the calibration is exact about 2.0 mm above the slats.
  X and Y give 1.8 to 2.3 mm. Assumes board and sheet lay flat.
- `metalfab_overlay.py --thickness 0.76` corrects for this. **Leave it off:** on the job 2 square the hole reads
  30.20 x 30.20 mm with it and 30.00 x 30.00 mm without, and the hole's centre is off by X -0.27, Y -0.08 with it and X +0.23, Y +0.03
  without. **Calipers: 29.95 wide, 30.05 tall** (user), so no correction fits better.
- Unexplained: the board suggests the calibrated height is 2.0 mm above the slats, the hole suggests about the top of the 22 ga sheet.
  A sheet that bows up by itself and is pressed flat by the board would do it [guess]. Check again before relying on this for thick plate.
- **Kerf, 22 ga: 0.064 mm full width (0.0025 in)** [measured by the user with a feeler gauge, 2026-12-26; 241 mm/s, 110 PSI air]. This is the
  value to use. A gauge finds the narrowest part of the slot, so the true width may be slightly more. Focus and height were not noted.
- Caliper cross-check, 2026-12-27: hole 29.95 x 30.05, dropped-out piece 29.9 (one figure), 30.00 mm path, no kerf offset. That gives about
  0.10 mm, good to about 0.05, so it agrees. Cut with Studio's preset (251 mm/s, 0.5 mm height).
- Not measured at the chart's 87 PSI, 240 mm/s, focus -1, 0.3 mm height.

## 10. Our G-code generator

`tools/metalfab_gcode.py` turns a DXF or SVG into cutter G-code. It has no network code. **First job cut 2026-12-27, section 11.**

```
python tools/metalfab_gcode.py part.dxf --at 505 270 --preset 22ga
```

It writes the G-code and a preview picture drawn from that finished G-code. Example: `examples/22ga-coupon.*`.

| Option | Meaning |
|---|---|
| `--at X Y` | bed position of the part's top-left corner, mm, as in Studio (required) |
| `--preset` | `22ga` (proven by the 2026-12-27 test cuts, section 11; includes kerf, lead-in and corner start) or `22ga-studio` (needs 116 PSI, over the compressor limit) |
| `--kerf` | **full** slot width; half goes on each side. Outlines grow, holes shrink |
| `--lead`, `--overcut` | mm; these work together, unlike in Studio. Lead-ins go on the scrap side |
| `--start side` or `corner` | where outer outlines start. Corner avoids a slow spot mid-side; holes always start mid-side |
| `--tabs N`, `--tab-size` | outer outlines only, placed on straight edges where possible |
| `--soft MM SPEED` | slow start over the full distance, with or without a lead-in |
| `--pierce POWER MS HEIGHT DUTY HZ DELAY` | repeat for level 2 |
| `--speed`, `--power`, `--duty`, `--hz`, `--height` | override the preset |
| `--units`, `--layer` | when the drawing doesn't state its size; cut only some layers |

Tests: `python tools/test_metalfab_gcode.py`. They rebuild nine of Studio's saved files and the file the cutter ran, byte for byte,
from the same toolpath points. [tested]

Limits:

- Holes are cut before the outline around them. Curves become short lines within 0.005 mm; arcs (`G2`) are not used.
- Drawings with blocks, clones, crossing outlines or an unclear size are refused with a reason. Text is skipped with a warning.
- Parts aren't nested or copied. Duty and frequency curves are not written; the factory rows may use them.
- Gas pressure and focus must be set by hand; the tool prints them.

## 11. First cut from our own software (run 2026-12-27 16:09)

Job: `examples/22ga-coupon.gcode.txt`, 3 x 1 in with a 1/4 in hole, at X505 Y270. Air 87 PSI (user's choice), focus -1, 0.3 mm height, 240 mm/s.

**How Studio loads a job** [read in the logs of three jobs]: `PUT /v1/filetransfer/upload` (`tmp.gcode`, filetype 1, size, MD5), send the file, then
`PUT /v1/processing/upload/config` with `fileType: txt`, a new `taskId`, `cap_alarm_temp: 65`, `cap_alarm_up_temp: 0.6`. The cutter then
reports `workReady` and waits. No start command was sent in any of them; the user pressed the button on the machine 18 to 24 s later.
Studio's cancel is `PUT /v1/processing/state`, `action: stop` [read].

1. **Done: the loader**, `tools/metalfab_load.py`. Tests: `tools/test_metalfab_load.py` (fake cutter).

   ```
   python tools/metalfab_load.py <ip> examples/22ga-coupon.gcode.txt --test
   python tools/metalfab_load.py <ip> examples/22ga-coupon.gcode.txt --cut --psi 87
   ```

   It re-checks the G-code, refuses if the cutter is busy or in alarm, and with `--cut` refuses if the gas is more than 5 PSI off (the cutter
   broadcasts `WELD_DEVICE AIR_PRESSURE` in kPa). It cancels if anything goes wrong or on Ctrl+C, which is **not an emergency stop**.
   It can't send a start command, or `autoStart`, which this protocol has and Studio uses for framing [read].
2. **Done, 2026-12-27 16:05: load and cancel on the real cutter.** It accepted the coupon, reported `workReady` with our task ID, and went back
   to `P_IDLE` after the cancel, all in about a second, with no alarms. [tested]
3. **Done, 2026-12-27 16:07: new close-up**, `captures/2026-12-27-first-cut/`. Since the 15:30 photo the sheet has shifted 0.7 mm towards the back
   and 0.0 mm sideways, measured on square 1. The coupon's spot was out of view (the head was moved at 15:47 with the lid open), but the
   15:30 photo shows it clear with about 17 mm to the nearest hole. The load test did not move the head: Y 225.8 before and after.
4. **Done, 2026-12-27 16:09: cut.** Loaded with `--cut --psi 87` at 85 PSI by the cutter's sensor; the user pressed the button; the cutter
   reported started, then finished, and went back to idle with no active alarms. [tested] **It cut all the way through** (user).
   Dross: none in the hole, none on the short sides, along the full length of both long sides.
   - Estimated peak speeds, using the estimator's acceleration: long sides 195 mm/s, short sides 113 mm/s, hole much slower. The programmed
     240 mm/s is not reached on a part this size.
   - Likely cause: about 85 PSI doesn't clear the metal at the higher speed [guess]. Against it: the ends of the long sides are slow too, so
     dross right up to the corners could mean cutting direction matters (long sides run along X).
   - Next test: `examples/22ga-coupon-110mms.gcode.txt`, the same coupon at 110 mm/s, X505 Y305, everything else unchanged.
     Cut 2026-12-27 about 16:16 at 86 PSI; the cutter reported it finished. **Result (user):** long-side dross down by more than
     half but not gone; hole clean; one short side clean, the other with 3 specks. Slower helps. But the long sides at 110 mm/s are worse than
     the first coupon's short sides at about the same estimated speed, so direction or edge length may matter too.
   - Next test: `examples/22ga-square40-70mms.gcode.txt`, a 40 mm square at 70 mm/s, X525 Y216. All sides run at the same speed, so a
     difference between X and Y sides means direction (nozzle centring, beam), and no difference means speed.
     Cut 2026-12-27 16:20 at 86 PSI; the cutter reported it finished. **Result (user):** two opposite sides clean, a few
     specks on the other two; which pair was not marked. Better again than 110 mm/s, and it depends on cutting direction. By the coupons'
     pattern the specked pair is probably front and back (cut along X) [guess]. The start mark is in the middle of the back side.
   - Both sides of a pair behaving alike argues against an off-centre nozzle, which should make opposite sides differ. A beam that is not
     round, or X-axis vibration, would fit better [guess].
   - Next test: `examples/22ga-rect-50mms.gcode.txt`, 22 mm (X) by 32 mm (Y) at 50 mm/s, X586 Y250.
     Cut 2026-12-27 about 16:24 at 87 PSI; the cutter reported it finished. **Result (user):** a few specks on the short sides
     (front and back, cut along X); none reported on the long sides (cut along Y). So cuts along X are the worse ones, and 50 mm/s is about the
     same as 70: slowing further has stopped helping. Next variable: focus, set by hand, at 50 mm/s and 87 PSI.
   - Focus test, same 22 x 32 mm piece each time: `examples/22ga-focus-test-1.gcode.txt` (X495 Y216) with the dial at -3 (set by the user).
     Cut 2026-12-27 about 16:28 at 87 PSI; the cutter reported it finished. **Result (user):** specks gone, only a slight ridge,
     the same on all four sides. **Best 22 ga setting at 87 PSI: 50 mm/s, focus -3, 0.3 mm height, 100% power.** One piece only. The
     difference between X and Y cuts is gone too. The
     gauge chart has -1 for 22 ga and -1.9 to -10 for thicker sheet; Studio's 22 ga preset showed -8. `22ga-focus-test-2.gcode.txt`
     (X586 Y290) is the focus -5 piece (dial set by the user).
     Cut 2026-12-27 about 16:34 at 86 PSI; the cutter reported it finished. **Result (user):** no specks, but a higher ridge
     than at -3. So -3 is the best of -1, -3 and -5.
   - Prepared for the remaining ridge, both at focus -3: `examples/22ga-air-test.gcode.txt` (X572 Y210, 50 mm/s, for 100 PSI) and
     `examples/22ga-speed-test.gcode.txt` (X470 Y292, 80 mm/s; planned for 87 PSI, cut at 97).
     Air test cut 2026-12-27 about 16:40 at 97 PSI; the cutter reported it finished. **Result (user):** minimal ridge line on all four
     sides, no specks. At 87 PSI the user called it a slight ridge, so more air seems to help a little (judged by eye, one piece each).
     **Best 22 ga setting so far: 50 mm/s, focus -3, about 100 PSI (97 measured before the cut), 0.3 mm height, 100% power.**
   - `examples/22ga-speed-test.gcode.txt` (80 mm/s) cut 2026-12-27 about 16:43 at 97 PSI, focus -3; the cutter reported it finished.
     **Result (user):** cleaner than 50 mm/s. **Best at that point: 80 mm/s, focus -3, about 100 PSI (97 measured), 0.3 mm height,
     100% power.** One piece.
   - Next: `examples/22ga-rect40x50-100mms.gcode.txt`, 40 mm (X) by 50 mm (Y) at 100 mm/s, X520 Y346, focus -3, 100 PSI. Larger because a
     22 mm side barely reaches 100 mm/s. Outside the close-up photos, so the user checked the spot by eye.
     Cut 2026-12-27 about 16:49 at 97 PSI; the cutter reported it finished. **Result (user):** cleaner than 80 mm/s.
     **Best at that point: 100 mm/s, focus -3, about 100 PSI (97 measured), 0.3 mm height, 100% power.** One piece.
   - Next: `examples/22ga-rect45x60-120mms.gcode.txt`, 45 mm (X) by 60 mm (Y) at 120 mm/s, X462 Y346, same focus and air.
     Cut 2026-12-27 about 16:52 at 97 PSI; the cutter reported it finished. **Result (user):** "perfect" on three of the four
     sides, no ridge to feel at all; the fourth still has one (the side with the start mark).
     **New best 22 ga setting: 120 mm/s, focus -3, about 100 PSI (97 measured), 0.3 mm height, 100% power.** One piece. 
     **Kerf at these settings: about 0.084 mm.** The piece measured 44.98 x 59.98 mm (user, calipers) against 45.00 x 60.00, cut with a
     0.064 mm setting: 0.064 + 0.02. Good to a few hundredths at best, from one reading each way.
   - Likely cause of that ridge: the cut starts and ends in the middle of that side, so the head stops and restarts there, and slower has
     meant more ridge at focus -3 [guess]. The generator now has `--start corner`, which starts outer outlines at a corner, running straight
     into the first side. Holes still start mid-side. Test piece: `examples/22ga-corner-start.gcode.txt`, 35 x 60 mm, X573 Y346, kerf 0.084,
     starting at the back right corner, otherwise the same settings.
     Cut 2026-12-27 about 17:00 at 97 PSI; the cutter reported it finished. **Result (user):** all four sides smooth, no ridge.
     Size not measured. **This is now the generator's `22ga` preset:** 120 mm/s, focus -3, 100 PSI, 0.3 mm height, 100% power,
     kerf 0.084 mm, 1 mm lead-in, corner start. Proven on one piece with straight sides. The coupon below then proved it with a 1/4 in hole.
     The skull further down adds fine detail and a cut of a few minutes. Not tested: large parts at full speed. Tabs were tried on 2026-12-28, see section 13.
   - Next: `examples/22ga-coupon-new-preset.gcode.txt`, the 3 x 1 in coupon with its 1/4 in hole at the new preset, X287.5 Y365.
     Cut 2026-12-27 about 17:04 at 97 PSI; the cutter reported it finished. **Result (user):** "hole is good, cuts are clean".
     Hole read 6.25 mm by calipers (user, one reading) against 6.35. The beam's centre line is a 6.27 mm circle and the slot adds to that, so a
     true 6.25 would mean the head cut inside its path. Caliper jaws about 1 mm wide would also read a 6.35 hole as 6.27. Not settled; the
     slug (should be 6.18 mm) or a 1/4 in drill shank will tell. No setting changed.
     Outline read 76.15 x 25.40 mm (user) against 76.20 x 25.40: width exact, length 0.05 short, near the limit of calipers. Kerf stays 0.084.
     It sits between two slats (about X278 and X373, from the photo), so the freed part drops instead of tipping on one.
   - Room left, from the 15:30 whole-bed photo flattened with `global_calib.json` (2.5 px/mm; the red dot lands within a few mm of the
     reported head position): the sheet runs from about X236 to past X610 and to about Y541 at the front. Map with every cut so far:
     `captures/2026-12-27-first-cut/bed-map.svg`. The raw whole-bed photo is turned: its right side is the front of the bed. Overlay: `captures/2026-12-27-first-cut/overlay-focus.svg`.
5. **Measure** length, width, hole, and check the cut went through everywhere.

**Risks**

- 87 PSI at 240 mm/s is untested. Studio's preset asks for 116 PSI at 251 mm/s, and its text warns that low pressure can stop the laser
  getting through and reflect it back at the source. Stop at once if sparks come up instead of down. Studio's own pressure warning
  is skipped when we load a job ourselves.
- `SHIELDING_GAS VALUE_LOW` in the logs means the pressure read zero; it had cleared before the cuts.

- Sending Studio's `gcode` field empty in the config request is accepted, and cancel works from `workReady`. [tested] Cancelling during a
  cut works too, tried 2026-12-28. [tested]
- `cap_alarm_temp` / `cap_alarm_up_temp`: Studio sends 80 / 0.8 if the material is marked carbon or galvanized steel, else 65 / 0.6
  [read]. The loader sends 65 / 0.6, as Studio did for the 22 ga squares.

### Skull and roses, 100 mm wide (cut 2026-12-27)

- **Cut 2026-12-27, finished 17:21,** at focus -3 and 97 PSI before the start (98 after). It ran to the end with no active alarms. **Result (user): clean.**
  So the `22ga` preset also handles fine detail at low real speeds. Air pressure during the cut was not noted.
- Source: `Dropbox/jobs/3rmzr-skull-with-rose-wall-decorskull.svg`, 222.6 x 207.2 mm as drawn. The user cut it on 2026-12-26 at 100 mm wide.
  Ours: `parts/skull-roses-100mm.svg` and `.gcode.txt`, X276 Y410, 100 x 93.1 mm, 146 cutouts plus the outline, about 3.6 m of cutting.
- Kerf correction is off (`--kerf 0`): 99 of 147 outlines have points too fine for it. Cutouts come out about 0.08 mm larger.
- Thinnest metal between cuts is about 0.2 mm on the drawing, before the slot takes its share; 8 spots are under 0.3 mm.
- **Speed is limited by the shape, not the lead-ins** (estimated with the estimator's constants): average 33 mm/s now, 36 with perfect
  lead-ins. Only 4 of the 147 outlines have any stretch that allows 100 mm/s. That suggested some ridge, as in the 50 mm/s test, but the user reports it clean.
- The converter now trims outlines that overshoot where they close, and starts cutouts too narrow for a lead-in right on the line.

## 12. Bed map used by the app (2026-12-27)

- `app/test_data/bed.json` holds the flattened photo, the sheet outline and every known cut. Since 2026-12-28 only the tests use it: a new copy starts with a blank sheet, `app/bed.json`. Your own sheets are in `jobs/sheets`. Fit on stock keeps clear of all of them.
- **The skull cut on 2026-12-26** is on it too: box X 345.4 to 445.4, Y 206.9 to 300 mm. The head partly hid it in the photo; the position comes from matching the drawing to the visible holes.
- The front right corner of the sheet is held in the clamp, which the head can't hit.
- With kerf 0.084 the skull now plans fully (147 cuts). The clean cut was made with kerf off, so the kerf version is **not proven on metal**.

- **The `22ga` numbers are locked** in the app, and `app/test_app.py` fails if they change. Try other numbers on a copy.

## 13. First cuts from SheetCut (2026-12-28)

All on 22 ga steel with the `22ga` preset. The full list is in [shop-test.md](shop-test.md).

- **An uncalibrated height sensor stops the job at its first cut** with alarm E104 (`FOLLOW_CAP`, `OPERATION_FAILED`), after about a second. The cutter still sends `WORK_FINISHED`. The alarm is
  only in the history, `alarmInfo`, so a job that ends far too early is the sign to look for. [read]
- **Calibrating:** PUT `/v1/peripheral/param` with `type: calibration`, `action: start`, the head over solid metal. It takes about 15 s and pushes `CAP_CALIBRATION` progress, then a result: 98 was a success. [read]
- **Size:** a 30 mm square with a 10 mm hole measured 29.92 x 29.97 mm, hole 9.95 mm. The edges looked perfect (user). Four 25 mm squares with shared cut lines were within 0.05 mm (user).
- **Lead-ins, on 30 mm holes:** straight 1 mm left no dross. Curved 3 mm left a bit where the circle starts, the same with and without a 1.5 mm lead-out (user). One plate only.
- **Overcut:** two 25 mm squares with 10 mm holes, one with 1 mm of overcut and one without. Both look fine, with no difference the eye can see (user).
- **Tabs:** two tabs of 0.5 mm held the way they should (user).
- **Cancel during a cut:** stopped a 58-shape job partway (user).
- **Loose pieces:** on six 22 mm squares with holes the head went round the ones already cut free, and nothing tipped (user).
- **Air:** 96 to 98 PSI before each cut. The lowest reading during a cut was 85 PSI. [read]
- **File connection:** the cutter seems to hang up on a file connection that sits idle, so the next photo failed with "closed the file channel". A fresh connection for each photo after a pause is the fix. [estimated]
- **Live view from repeated stills:** about 0.8 pictures a second (user).

## Sources

1. [tarballz/metalfab, CNC table notes](https://github.com/tarballz/metalfab/blob/main/docs/cnc-table-integration.md): notes on the HJ003, firmware 40.70.013.4; its author had no cutter to test on.
2. [thecodingdad/ha-xtool, PROTOCOL.md](https://github.com/thecodingdad/ha-xtool/blob/main/docs/PROTOCOL.md): protocol notes covering HJ003.

See also [software-research.md](software-research.md).
