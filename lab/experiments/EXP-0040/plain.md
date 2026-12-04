# EXP-0040 in plain words

**Bottom line:** Rematch will wrongly tell about half as many players that they fail to convert winning positions. The price is that it tells some players who really do fail later than it does now.

## What we asked

Rematch was telling some players with no real problem that they let won games slip. Why does it do that? Can we stop most of those false alarms without hiding the players who really do throw away won positions?

## Why it matters to someone learning

A false weakness sends your practice the wrong way. A hidden real one leaves you repeating the mistake.

## What we found

The problem was in how Rematch guessed before it had much evidence. For converting won games it started from a guess of "half the time", far worse than the evaluation predicts. With only a dozen or two won positions to go on, that guess made a few unlucky players look worse than they were. We changed the starting guess to what the evaluation predicts, as Rematch already does for every other mistake. Among 12,288 simulated players with nothing wrong, false alarms about converting fell from about one in 38 to one in 80 at 30 games. Among simulated players who really do let won positions slip, about one in twelve was no longer told so after 80 games.

## What changes in Rematch

The new starting guess becomes part of the next version of the algorithm, once the product code is shown to give the same answers as the experiment.

## How this helps us improve Rematch

One source of false weaknesses is now understood and halved. The rest come mostly from hanging pieces and low-clock blunders, so the next experiment looks at those.

## What we still don't know

How often real players see a false weakness, since our players were simulated. Overall, Rematch still shows about one player in seven with nothing wrong a weakness, well above our target of one in twenty.
