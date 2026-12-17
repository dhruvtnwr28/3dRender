# Capture guide: filming for a good splat

The reconstruction can only be as good as the video. Nearly every failed scene goes back to one of three causes: **motion blur**, **too little overlap between frames**, or **surfaces COLMAP can't match** (glass, mirrors, blank walls).

## Before you press record

- **Clean the lens.** A smudge becomes a haze on every frame.
- **Lighting:** bright, even, and constant. Daylight through windows plus room lights is ideal. Avoid flickering LEDs/tube lights (they band on video) and anything that switches on or off mid-capture.
- **Lock exposure and focus.** On iPhone and most Androids, long-press on the subject until "AE/AF Lock" appears. Brightness changing between frames makes the same surface look like two different colours, which shows up as floaters.
- **Settings:** 4K at 30 fps, or 1080p at 60 fps if 4K isn't available. Turn off "Action mode" or ultra stabilisation, because it warps frames. Normal stabilisation is fine. Use the main (1×) lens and **never zoom** while recording.
- **Clear the scene of motion:** no people walking through, no pets, no fans, no screens playing video, no curtains blowing.

## How to move

**Slowly.** About one small step per second, and turn your body more slowly than feels natural. If a still frame from your video looks blurry, you moved too fast.

**Object on a table (orbit):**
1. Walk a full circle around it with the phone at chest height, pointing at the object and keeping it filling about half the frame.
2. Do a second circle higher, looking down at about 45°.
3. Do a third, lower circle if the underside matters.

**Room (inside-out):**
1. Walk the perimeter of the room facing **inwards** towards the opposite wall, keeping about 1 m from the walls.
2. Then walk a loop through the middle facing **outwards** towards the walls, at a different height.
3. Point at corners and furniture, which have lots of texture, rather than at a plain wall from close up.

**Overlap:** every part of the scene should appear in many consecutive frames. Avoid fast pans, spinning in place from one spot, and turning around quickly.

**Length:** **1–2 minutes.** Shorter usually means too few viewpoints; longer just costs training time. The pipeline samples 2–3 frames per second and keeps 150–300 of them.

## Things that will cause trouble

| Problem | Why | What to do |
|---|---|---|
| Glass, mirrors, glossy screens | Their appearance changes with viewpoint, so COLMAP finds false matches | Cover them, or accept a hole/ghost |
| Large plain walls, white ceilings | No features to match | Include textured objects in every shot |
| Very dark rooms | Noise plus slow shutter causes blur | Add light |
| Moving objects | They're in a different place in each frame | Wait, or remove them |
| Repetitive patterns (tiles, blinds) | Ambiguous matches | Make sure other features are in frame too |
| Very thin structures (wires, plants) | Hard for both SfM and 3DGS | Expect softness |

## After filming: check it quickly

```bash
python pipeline/run.py --video room.mp4 --name room-test --preset fast
```

`--preset fast` trains for about 7k iterations (around 5–10 min on a mid-range GPU). Look at three things:

1. `results/room-test/frames_report.json` → if lots of frames say `"blurry"`, re-film more slowly.
2. The poses stage line `Registered N/M frames` → below 70 % means re-film (the pipeline stops and lists what to fix).
3. The scene in the viewer → if it looks right, run the full-quality version: `python pipeline/run.py --video room.mp4 --name room`.
