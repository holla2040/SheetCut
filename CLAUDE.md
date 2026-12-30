# SheetCut

## Talking to the user

- The user has run this cutter and SheetCut every day since 2026-12-26 and knows both. Don't hand-hold.
- Don't explain how to load, calibrate, set the gas, focus or nozzle, take the picture, place parts, or press the button. Don't repeat steps or settings they already have.
- Say what changed or what was found, in a sentence or two, then stop. Add a setup detail only if it's new or differs from what they'd expect.
- Do speak up about something wrong that they can't see, such as a reading that doesn't fit.

## Working on SheetCut

- Restart it with `python -B -X utf8 app/server.py`. It must never open a browser window by itself; the open one comes back.
- Never restart it during a job, or with the gas valve open.
- After changing a job from here, check what the phone has (material, speed, position) again right before the user cuts. A thick piece was once cut with the wrong settings because that check was only made earlier.
