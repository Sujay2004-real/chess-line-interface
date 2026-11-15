# Time controls

[Back to the project](../README.md) · [Playing](PLAYING.md) · [Time controls](TIME_CONTROLS.md) · [Terminal setup](TERMINALS.md)

![The time-control dialog](media/time-settings.png)

Choose a preset, or enter your own rule in the **Custom time control** field.

## Choose your pace

Thirty presets are included, and every preset can be customized.

| Format | Examples |
| --- | --- |
| Untimed | No time limit |
| Hyperbullet | 15 seconds, 30 seconds |
| Bullet | 1+0, 1+1, 2+1 |
| Blitz | 3+0, 3+2, 5+0, 5+3, 5+5 |
| Rapid | 10+0, 10+5, 15+10, 20+0, 25+10, 30+0 |
| Classical | 30+20, 45+15, 60+0, 90+30 |
| Tournament | 40 moves in 90 minutes, then 30 minutes; +30 seconds throughout |
| Simple delay | 5 minutes with a 5-second delay |
| Bronstein delay | 5 minutes with a 5-second delay, shown in the main display |
| Hourglass | 3 minutes each; used time transfers to the opponent |
| Per move | A fresh 30 seconds for every move |
| Correspondence | 1, 3, or 7 days per move |

Preset category names are convenient labels, not tournament classifications.
There is no fixed list of allowed minute/second combinations: enter a custom
control in the setup dialog or pass it with `--time`.

### Custom controls

| Control | Meaning |
| --- | --- |
| `untimed` | No clocks |
| `3+2` | 3 minutes per player, with a 2-second Fischer increment |
| `45s+1` | 45 seconds per player, plus 1 second per move |
| `0+1` | Each player starts with 1 second and gains 1 second after every move |
| `1h30m+30s` | 90 minutes plus a 30-second increment |
| `delay:5+5` | 5 minutes; wait up to 5 seconds each turn before deducting time |
| `bronstein:5+5` | 5 minutes plus 5 seconds of delay; display counts immediately |
| `hourglass:3` | Transfer each second used to the opponent's clock |
| `permove:30s` | Reset the player's allowance to 30 seconds after every move |
| `40/90+30;30+30` | 40 moves in 90 minutes, then add 30 minutes; +30 seconds per move |
| `40/120;20/60;15+30` | 40 moves in 2 hours, 20 in 1 more hour, then 15 minutes +30 seconds |
| `correspondence:1d` | One real-world day to complete each move |

**Base times without units mean minutes. Bonuses/delays without units mean seconds.**
Use `s`, `m`, `h`, or `d` explicitly if you prefer. Separate tournament stages with
`;` or `,`. Each non-final stage needs a move count; the last covers the rest of
the game. Up to eight stages are supported, using sudden death or increments.

### What the clocks do

- **F2** starts, pauses, or resumes a casual local game. Review deliberately pauses it.
- Elapsed local time uses a monotonic clock. Move entry, errors, help dialogs,
  and the promotion chooser all use the player's time.
- A move submitted at or after flag fall is rejected. An increment cannot rescue it.
- Fischer bonuses are added **after** a completed move. Normal games begin with
  their stated base time; `0+N` is the special case that starts with N seconds.
- Simple delay does not deduct from the main time during the free delay.
  Bronstein initially includes the delay in the displayed time, counts down
  immediately, then refunds up to the used delay. Neither accumulates unused
  delay. Their total thinking allowance is equivalent.
- A stage's move count is **per player and per stage**. The next time allotment
  is added after that player completes the required moves; unused time carries
  over. A new stage's increment starts on that player's next move.
- Correspondence uses the computer's UTC time when restoring the deadline and
  **keeps running while the app is closed**. It cannot be paused, even in review.
- On a timeout, the result is drawn if python-chess finds that the opponent has
  insufficient mating material; otherwise the opponent wins. Material detection
  does not attempt to solve every theoretically dead position.

This is a casual local two-player release. Both players can use its pause and
review features; clocks and results are stored locally.
