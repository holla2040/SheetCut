# SheetCut

**TL;DR: SheetCut turns scrap sheet back into stock.** It's a full drawing, nesting and cutting program for the xTool MetalFab that knows what's really on the bed.

- **Leftovers become usable.** It photographs the bed, finds the sheet and its holes, and remembers every cut you make.
- **One command fills the sheet.** It packs parts by their true shape, not a box around them, up to 3,000 at a time. Ask for a number, or as many as will fit.
- **Less cutting.** Neighboring parts can share one cut line, which saves metal and laser time.
- **No path programming.** It works out inside and outside cuts, kerf, lead-ins and cutting order, and steers the head around loose pieces that could tip up.
- **Mistakes show up before metal is wasted.** It rechecks the job after every change. You can play the cut back at up to 100 times speed and see every piece that will come loose.
- **It won't load a bad setup.** Wrong air pressure, an open lid, an uncalibrated sensor or metal that's already gone all stop the job from loading.
- **Start from almost anything.** Open DXF, SVG, PDF, LightBurn or Illustrator files, trace a photo, or draw it there with a full set of tools.
- **One design becomes a batch.** Paste in a spreadsheet and get a named or numbered part for every row.
- **Settings you can trust.** Dial in a material once and lock it. Each layer can use its own.
- **Run it from your phone.** Stand at the machine and move the head, calibrate, load, pause and stop from a page made for a phone, while the PC stays in step.
- **Design by voice.** Connect an AI assistant that takes speech, such as Claude, say what you want, and watch it draw, arrange and nest your parts on the open drawing.

**It's real:** SheetCut went from an empty folder to clean parts, within about a tenth of a millimeter, in about a day. It's free and open source.

![A used sheet in SheetCut, with its old holes marked in red and a new part placed beside them](docs/images/main.jpg)

## About

A drawing and job-planning app for the xTool MetalFab 800 W laser cutter, with the command-line tools and measurements behind it.
Unofficial, and not supported by xTool.

**Nothing here can start a cut: that takes the button on the machine.** The app has a practice cutter that runs on the same PC. It can also connect to the
real one to load a job, move the head and take snapshots, from this PC, another one or your phone, with no login. It was tried on the real machine from 2026-12-28 to 30, on 22ga, 18ga, 16ga, 14ga, 11ga and 5/16 (8 mm) steel only: [the results](docs/shop-test.md).

## Install it

New here? Open the [quick start guide](docs/quick-start.html) from your copy of SheetCut, in a browser.

1. Install Python 3.10 or newer from [python.org](https://www.python.org/downloads/). On Windows, tick **Add python.exe to PATH** while installing.
2. Download or clone SheetCut, and open a terminal in its folder.
3. Install what it needs, listed in [requirements.txt](requirements.txt):

On Windows:

    py -3 -m pip install -r requirements.txt

On a Mac or Linux, in a virtual environment. Run the `activate` line again in each new terminal before starting SheetCut:

    python3 -m venv .venv
    source .venv/bin/activate
    python3 -m pip install -r requirements.txt

4. To trace pictures, get [Potrace](https://potrace.sourceforge.net/#downloading), a free program that SheetCut runs separately. Without it, tracing still works, but uses a simpler tracer.
   - **Windows:** download the latest `win64.zip` and extract it. In the Start menu, open **Edit environment variables for your account**, pick **Path > Edit > New**, and paste the folder that has `potrace.exe` in it.
   - **Mac:** `brew install potrace`
   - **Linux:** `sudo apt install potrace`, or your system's own package tool.

Start SheetCut again afterwards. Potrace has its own license, the GPL, and isn't part of SheetCut.

## Photos to metal art

**To use this, you have to provide your own Gemini API key.** Everything else in SheetCut works without one.

Drop a photo on the sheet and choose **Make metal art**. Google's Gemini redraws it in Notan style, flat black and white shapes, and SheetCut adds thin bridges so nothing falls out. Each redraw sends the picture to Google and is a paid call on your key. Anyone who can open your SheetCut can use it, so start it with `--host 127.0.0.1` if you don't want that.

1. Get a key from [Google AI Studio](https://aistudio.google.com/apikey), with billing turned on.
2. Save it as `GEMINI_API_KEY`:
   - **Windows:** in the Start menu, open **Edit environment variables for your account**, press **New**, and enter `GEMINI_API_KEY` and your key.
   - **Mac or Linux:** add `export GEMINI_API_KEY=your-key` to your shell's startup file, such as `~/.zshrc` or `~/.bashrc`.
3. Start SheetCut again. In a terminal, open a new one first.

The method is [NeedItMakeIt](https://www.youtube.com/@NeedItMakeIt)'s, from [this video](https://www.youtube.com/watch?v=OXh7r_nBAEA), by way of [notan-cut](https://github.com/holla2040/notan-cut).

## Run it

    python3 app/server.py                     # any PC on the network can open it, no login
    python3 app/server.py --host 127.0.0.1    # this PC only

On Windows, double-click `SheetCut.cmd`, or type `py -3` instead of `python3`.

- **On this PC:** open `http://localhost:8610` in your browser. Add `--browser` to have SheetCut open it, or `--port 8620` to use another port.
- **On a phone, or another PC:** on the same Wi-Fi, press the phone button right of **Fit to sheet** and scan the code, or type the address under it, such as `http://192.168.0.10:8610`. A phone gets [its own page](docs/phone.md).
- **To stop it:** close its window, or press Ctrl+C.

## AI assistants (MCP)

Open SheetCut, then connect an assistant on the same computer:

    claude mcp add --transport http sheetcut http://localhost:8610/mcp

It works on the open drawing. It can't save, load or start a job, or change a material. At the cutter it can only open or close the gas valve. More in the [user guide](docs/user-guide.md).

## Tune your own materials

SheetCut comes with settings for six thicknesses of steel, 22ga to 5/16 (8 mm). The five up to 11ga were tuned on one real MetalFab; the 5/16 is xTool's row, cut once. **Cut a test piece on your machine before you trust any of them.**

**For another metal or thickness, follow [Tuning a material](docs/tuning-a-material.md).** You cut one small square at a time, change one setting between pieces, keep the cleanest, then set the kerf from calipers and lock it.

Ours were found in conversation with Claude Code, connected to SheetCut over MCP. The person at the cutter said how each piece came out, and Claude Code set up the next one. The guide shows how to do that with your own copy, or without an assistant.

Your settings are kept in `jobs/materials.json` and your notes on them in `jobs/material-notes.json`. Both are in git, so commit yours before you pull changes from here.

## Documents

| | |
|---|---|
| [docs/quick-start.html](docs/quick-start.html) | Install it, try a practice cut, then cut a real part. Open it from your copy of SheetCut, in a browser |
| [docs/features.md](docs/features.md) | Everything it does, with screenshots. Also as a [PDF](docs/SheetCut-features.pdf) |
| [docs/user-guide.md](docs/user-guide.md) | How to use the app |
| [docs/phone.md](docs/phone.md) | How to run the cutter from your phone |
| [docs/plan.md](docs/plan.md) | What's built, what's next, safety rules |
| [docs/characterization.md](docs/characterization.md) | Everything measured about the machine: G-code, network, cameras, test cuts |
| [docs/tuning-a-material.md](docs/tuning-a-material.md) | How to find and lock the settings for a new metal or thickness |
| [docs/shop-test.md](docs/shop-test.md) | What was tried on the real machine, and the results |
| [docs/software-research.md](docs/software-research.md) | Other software and projects |

## Folders

| | |
|---|---|
| `app` | The program |
| `tools` | Command-line tools: make G-code, check and load it, take snapshots |
| `jobs` | Saved jobs, with one example, and the cut settings |
| `examples` | The test pieces cut on 2026-12-27 |
| `captures` | Snapshots, calibration and xTool Studio's own files, used by the tests |
| `docs/reference` | Gauge chart, air-pressure test sheet, a sample Studio project and readings from the machine |

## Tests

    for t in app/test_*.py tools/test_*.py; do python3 -B "$t"; done

They use a fake cutter. `app/test_screen.py` tests the screen in a real browser and needs Playwright; without it, that one is skipped.

## License

MIT, see [LICENSE](LICENSE). xTool and MetalFab are trademarks of their owner. Two things are left out because they belong to others:
xTool's settings spreadsheet and the skull artwork. The skull is a free download from
[free-dxf.com](https://free-dxf.com/design-skull-with-rose-wall-decorskull/free-download-dxf-cdr-ai-svg/3rmzr), whose terms don't allow
republishing it. Without it, the tests that need it are skipped and the bed map leaves those two cuts out.
