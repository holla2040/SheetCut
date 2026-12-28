# Alternative software for the MetalFab cutter: research

Searched 2026-12-27.

## Answer

**No one was found building a replacement for xTool Studio on the MetalFab cutter.** Two other projects
have already published useful notes on how it works.

Not covered: Reddit (blocked for Claude) and Facebook groups (need a login; skipped by choice). Web searches surfaced no
relevant posts from either. Someone could be working on this there.

## Official position

- xTool: third-party software, "including CYPCUT, is not supported" on the MetalFab cutter. [xTool FAQ](https://support.xtool.com/article/2062)
- LightBurn 2.2 lists MetalFab as unsupported. It does support the D1, S1, F1, F2 and P2 families. [LightBurn docs](https://docs.lightburnsoftware.com/2.2/Reference/DeviceTypes/xTool/)
- LightBurn thanks xTool for ongoing help and is exploring the P3 and X1 next. MetalFab is not mentioned. [LightBurn announcement, Oct 2026](https://forum.lightburnsoftware.com/t/xtool-compatibility-update/193347)

LightBurn already speaks xTool's network protocol for some models, so a MetalFab feature request is reasonable.

## Projects worth knowing

| Project | What it offers | Limits |
|---|---|---|
| [tarballz/metalfab](https://github.com/tarballz/metalfab) | Diagnostics for the 800 W **welder**, plus notes on the cutter and the welder-cutter link. Active Dec 2026. | Aimed at a home-built CNC table. Author has no stock cutter. No license shown, so ask before reusing code. |
| [thecodingdad/ha-xtool](https://github.com/thecodingdad/ha-xtool) | Home Assistant integration that lists MetalFab. MIT license. Thorough protocol document and Python code. | Monitoring and job buttons; it does not create or send cutting jobs. |
| [1RandomDev/xTool-Connect](https://github.com/1RandomDev/xTool-Connect) | Lets LightBurn send to an xTool D1 Pro by acting as a GRBL device. | Different machine and protocol. Useful as a pattern. |
| [FixingFutureProblems/xtool-metalfab-addons](https://github.com/FixingFutureProblems/xtool-metalfab-addons) | MetalFab slats, stops and tube fixtures. | Hardware only; mostly concepts. |
| [unofficial-xcs-writer](https://github.com/RichardMcQuiston01/unofficial-xcs-writer), [lbrn2xcs](https://github.com/Sand-Point-Studios-LLC/lbrn2xcs) | Create Studio project files from outside Studio. | Still needs Studio to run the job. MetalFab support not checked. |
| [Rayforge](https://pypi.org/project/rayforge/) | Open-source laser app with custom G-code dialects. | No MetalFab driver found. |

## Options

| | Approach | Gain | Effort |
|---|---|---|---|
| A | Script that turns DXF/SVG into a ready-made Studio project with presets applied | Skips most clicking; Studio still runs the job | Low |
| **B** | **Dedicated MetalFab app: DXF in, G-code out, sent over the network** | Full workflow control, no Studio | Medium |
| C | Bridge that makes the MetalFab look like a LightBurn-supported device | Familiar interface | Medium; LightBurn has no pierce, gas or follow-height concepts for this machine |
| D | Replace the machine's firmware | Total control | High, with risk to safety interlocks. Not recommended |

**Chosen: B.** Progress is in [MetalFab-software-plan.md](MetalFab-software-plan.md).

**Recommendation: B, in small steps.** Studio's slowness is in the PC software, so there is no need to touch the firmware.

1. **Read only.** Connect and read status, head position and motion settings.
2. **Generate offline.** DXF to G-code for one material, compared with Studio's output for the same part.
3. **Upload without starting.** Frame first, then start from the machine's own button.
4. **Improve.** Nesting, lead-ins, common-line cutting, presets from the gauge chart, corner power tuned to real motion limits.

### Safety rules for a custom sender

- Keep the lid, key, e-stop and collision checks in the machine; never bypass them.
- No automatic start. Someone presses the button at the machine.
- First runs: framing path with zero power, then scrap.
- Firmware updates may change the protocol. Record the working version before updating.
