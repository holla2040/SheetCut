# Tuning a material

How to find the cut settings for a new metal or thickness, and lock them in. The trade calls this cut parameter development.

It's the method used for 18ga, 16ga, 14ga and 11ga steel on 2026-12-29 and 2026-12-30, on one xTool MetalFab 800 W. The results of each are in [shop-test.md](shop-test.md).

It was done as a conversation: one person at the cutter, and Claude Code connected to SheetCut. You can [do it the same way](#doing-it-with-claude-code), or by yourself with the same steps.

**In short:** start from a known row, cut one small plain piece at a time, change one setting at a time, keep the cleanest, then set the kerf from a measured piece and lock it.

## If you cloned this repo

- **Our tuned materials come with it,** in `jobs/materials.json`, and show up locked in SheetCut. They're from one machine, so cut a test piece with each before you trust it on a real part. Lens, nozzle, gas and steel all differ.
- **To adjust one of ours,** press **Copy to change** and start at step 4.
- **You need:** a MetalFab that SheetCut [connects to](user-guide.md), calipers, a scraper, a marker, flat scrap of the metal, and the gas and nozzle for it.
- **Oxygen feeds fire.** Follow xTool's instructions for oxygen, keep oil and grease away from the fittings, and stay with the machine while it cuts. Pieces come out very hot.
- **Pulling our later changes** can clash with your own materials, since both are in `jobs/materials.json`. Commit yours first.

## Doing it with Claude Code

This is how the settings here were found. Claude Code was connected to SheetCut's MCP server and had this repo open. The person cut, looked and measured, and said what they saw, typing or by voice. Claude Code set up the next piece.

**Set it up once,** on the PC that runs SheetCut:

    claude mcp add --transport http sheetcut http://localhost:8610/mcp

Then open SheetCut in your browser, and start Claude Code in the repo's folder.

| You | Claude Code |
|---|---|
| Measure the sheet, set the gas, nozzle and focus | Finds the closest starting row |
| Place the piece, load it and press the button | Draws the test piece and puts the settings on its layer, over MCP |
| Judge the edge and say what you see | Suggests the next setting to try, one at a time |
| Measure the best piece and read out the sizes | Works out the kerf |
| Decide when it's good enough | Writes the material, the records and the commit, in the repo's files |

It goes like this:

> **You:** Let's tune 14ga steel on oxygen. It measures 2.00 mm.
> **Claude Code:** Draws the 28 mm square and sets 60 mm/s, focus -5.
> **You:** Mostly clean, a few specks. They come off with a fingernail.
> **Claude Code:** Sets 50 mm/s for the next one.
> **You:** Rougher.
> **Claude Code:** Sets 70.
> **You:** Didn't cut through.
> **Claude Code:** Keeps 60 and moves on to focus.

- **It can't see the piece or start a cut.** Your eyes and calipers are the test. Say what you see plainly: smooth, ridges at the bottom, a lump at one corner.
- **Over MCP it can't change or save a material,** or set pierce or slow start. It did that here by editing `jobs/materials.json`, with SheetCut restarted afterwards. You can do the same in the app with **Save as material** and **Lock settings**.
- **It can open the gas valve** for up to a minute when you ask, so you can set the pressure with the gas flowing.
- **Check the material, speed and position on the screen or phone right before you press the button.** One thick piece was cut here with another material's settings, because the two didn't match.
- **Never let it restart SheetCut during a job.**

## Rules for the whole job

- **Cleanest edge wins.** Cutting time doesn't matter.
- **Change one setting between pieces.** If two change, you can't tell which one did it.
- **Cut one piece at a time,** and write the setting on it as it comes out.
- **Make the layer match the machine.** Put the focus and pressure you're really using on the layer before each cut. Three 11ga pieces were saved as focus -7 when the dial was at -6.
- **Cut every piece in a similar spot,** about 50 mm from the clamp and 9 mm or more from a slat. On 18ga, good settings looked bad next to the clamp.
- **Keep the pieces plain.** Slots and slits cut in the edge to mark a piece collected dross and spoiled the comparison.

## 1. Measure and name it

Measure the sheet with calipers. Name the material by gauge, measured thickness and gas:

`14ga steel (0.079in / 2.00mm), oxygen`

## 2. Pick a starting point

Use the closest of these, in this order:

1. A locked material of nearly the same thickness, with the same gas.
2. xTool's row for that thickness at 800 W, from their recommended settings. Their spreadsheet isn't in this repo, because it's theirs.

Treat xTool's rows as a starting point only. A row estimated from another metal sent us to the SaveGas 4 mm nozzle on 16ga, and the head pushed down on the sheet. We don't use that nozzle.

What has worked so far:

| Steel | Gas | Nozzle | PSI | Speed | Focus | Height | Corner power | Kerf | Pierce |
|---|---|---|---|---|---|---|---|---|---|
| 22ga, 0.76 mm | air | ordinary 2 mm | 100 | 120 | -3 | 0.3 | off | 0.084 | none |
| 18ga, 1.19 mm | air | ordinary 2 mm | 100 | 70 | -2 | 0.3 | off | 0.11 | none |
| 16ga, 1.49 mm | oxygen | DL 1 mm + 20 mm tube | 8.7 | 60 | -5 | 0.6 | 60 % | 0.35 | A |
| 14ga, 2.00 mm | oxygen | DL 1 mm + 20 mm tube | 8.7 | 60 | -6 | 0.6 | 60 % | 0.35 | A |
| 11ga, 3.00 mm | oxygen | DL 1 mm + 20 mm tube | 5 | 35 | -5 | 0.7 | 60 % | 0.41 | B |
| 5/16, 7.80 mm | oxygen | DL 1.2 mm + 20 mm tube | 8.7 | 10 | -7 | 0.8 | off | 0.70 | C |

Speed is in mm/s, height and kerf in mm. Power is 100 % for all of them. The 5/16 row is xTool's, cut once and not tuned.

| Pierce | Time | Height | Duty | Frequency | Then wait |
|---|---|---|---|---|---|
| A | 300 ms | 6 mm | 55 % | 500 Hz | 200 ms |
| B | 800 ms | 6 mm | 80 % | 3000 Hz | 200 ms |
| C, first step | 5000 ms | 20 mm | 95 % | 3000 Hz | 500 ms |
| C, second step | 4000 ms | 6 mm | 90 % | 1500 Hz | 500 ms |

**Air or oxygen:** air was clean on 22ga and 18ga. On 16ga it never got clean at any speed from 15 to 80 mm/s, and oxygen did.

## 3. Draw the test piece

A plain **28 mm square with a 12.7 mm hole** in the middle. It has straight sides, corners and a hole, so one piece shows the edge, the corners and both sizes.

Use the same drawing for every cut, so the pieces compare.

## 4. Cut the first piece

Cut it at the starting settings and see which of these you have:

| Result | Do this |
|---|---|
| Drops out | Go on to step 5 |
| Doesn't cut through | Slow down, by 5 to 10 mm/s on thin steel |
| Cuts through except where it starts | Look at the pierce: more time first |

## 5. Speed

Hold everything else. Cut one piece slower and one faster than the start, about 10 mm/s apart, or 5 on 3 mm steel.

- Keep going in the direction that gets cleaner, until it gets worse again.
- Slower isn't always cleaner. On 14ga, 50 mm/s was rougher than 60, and 70 didn't cut through.

## 6. Focus

At the best speed, cut one piece 1 mm either side of the starting focus. Keep going the way that gets cleaner until it gets worse.

Then try speed once more at the new focus, in 5 mm/s steps. On 14ga that confirmed 60 against 55 and 65.

## 7. Gas pressure, on oxygen

Leave air at 100 PSI. On oxygen, try lower pressure, most of all on 3 mm and thicker. It made the biggest difference of anything on 11ga:

| PSI during the cut | 11ga edge |
|---|---|
| 9.3 to 11.6 | Sawtooth ridges, worst at the bottom |
| 6.8 to 8.6 | Much smaller ridges |
| 4.4 to 6.2 | No dross, very smooth sides |

- **Set it with the gas flowing.** It reads 1.5 to 2 PSI higher once the valve shuts.
- **Put the new pressure on the layer too.** SheetCut won't load a job when the reading is more than 5 PSI off.
- If the sides show ridges, try this before spending more pieces on speed and focus.

## 8. Corners and the end of the cut

- **Lump or joined metal at the corners:** set corner power. On 16ga, 60 % was best, 40 % also cut through, and 25 % left the corners joined. It's under **More settings**.
- **Lump where the cut ends:** try a lead-out, which finishes the cut in the scrap. This came up on the 5/16 piece and hasn't been tried yet.

## 9. Judging a piece

Compare the pieces side by side, bottom edge first:

1. Did it drop out by itself?
2. **Dross:** none, comes off with a fingernail, comes off with a scraper, or stuck on.
3. **Sides:** smooth, fine lines, or sawtooth ridges.
4. **Corners and the hole:** lumps, or burned corners.
5. **Same on all four sides?** If only one side is bad, suspect the spot on the bed before the setting, and cut it again somewhere else.

## 10. Kerf

Do this last, because speed, focus and pressure change it. Let the best piece cool, scrape it, and measure the outside both ways and the hole.

- **Kerf from the outside** = kerf it was cut with + drawn size - measured size
- **Kerf from the hole** = kerf it was cut with + measured size - drawn size

Example, 11ga cut with 0.35: the outside measured 27.87, so 0.35 + 28 - 27.87 = 0.48. The hole measured 12.7, so 0.35. The middle is 0.41.

The outside usually asks for more than the hole, and one kerf can't make both exact. A bigger kerf makes the outside bigger and the hole smaller. Use the middle, unless one of the two has to fit something.

| Steel | From the outside | From the hole | Set to |
|---|---|---|---|
| 14ga | 0.43 | 0.25 | 0.35 |
| 11ga | 0.48 | 0.35 | 0.41 |
| 5/16 | 0.94 | 0.40 | 0.70 |

## 11. Cut it once more

Cut one last piece with everything set, kerf included. It should be as clean as the best one and close to size. If it isn't, go back to the step that fits what you see.

This step was skipped for the 11ga and 5/16 kerfs, so those two are worked out but not proven.

## 12. Lock it and write it down

1. **Save as material**, with the name from step 1.
2. **Lock settings.** To try something later, use **Copy to change**. The locked one stays as it was.
3. **Notes:** write what the numbers don't say, such as dross that needs a scraper, or a lump at the end of the cut.
4. **Record it in [shop-test.md](shop-test.md):** the settings, what each speed, focus and pressure looked like, what wasn't tried, and the measured sizes.
5. **Commit it** to your own copy. The settings are in `jobs/materials.json` and the notes in `jobs/material-notes.json`.

## Record sheet

One line per piece:

| Piece | Speed | Focus | PSI while cutting | Corner power | Dropped out? | Dross | Sides | Corners |
|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | |
| 2 | | | | | | | | |
| 3 | | | | | | | | |

Best piece: ____ Cut with kerf: ____ Outside: ____ x ____ Hole: ____ New kerf: ____
