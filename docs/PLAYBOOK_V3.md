# Viralyst playbook v3 (2026-12-17)

## What the data said (Dec 1-16, YouTube Analytics)
- 97% of views come from the Shorts feed; search is 3%.
- Only ~47% of feed viewers stay (engagedViews/views). Target: 65%+. **The first second is the #1 problem.**
- Those who stay watch 60-96% of the video. Content and length are fine.
- 0 shares on every video, 4 subscribers gained in total. Videos are "nice to know", not "send to a friend".
- Winners had a jaw-drop hook: sausage unlocks phones, 11 days awake, phone dies at 40%. Textbook facts (ice floats) lose.

## Engine v3 (engine/render2.py)
- `"hook"` in the storyboard: big headline visible on **frame 0**, the most shocking claim in max 5 words.
- Cuts every <=2.2 s (optional `"clips": [...]` per scene for different footage).
- Synth music bed (royalty free), whoosh on cuts, pop on big text, riser into the final question.
- Voice af_heart at 1.15x, tighter pauses.
- "FOLLOW FOR ONE A DAY" pill during the final hold.

## Script rules
1. Line 1 = the hook, spoken in under 2 s, and it must make sense with the sound off (hook text says it).
2. Lead with the weirdest fact, explain after. Never open with "Have you ever wondered".
3. 6-7 lines, 20-28 s.
4. Ending: a two-sided question people can answer in one word (team A or team B).
5. Topic filter, ranked: (a) something the viewer does every day + a surprising cause, (b) a myth everyone believes, (c) "you've been doing X wrong", (d) a jaw-drop animal or history fact with a number. Avoid textbook explanations with no twist.
6. Shareability check: would someone send this to a friend with "wait, did you know this?". If not, find a sharper angle or drop it.

## Measuring
- Dec 18-20 = v2 (baseline), Dec 21-24 = v3. Compare engagedViews/views, avg view %, subs and shares about 7 days after Dec 24.
