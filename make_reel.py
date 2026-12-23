"""Make today's reel. Usage: python make_reel.py [--script saved.json]"""
import argparse
import datetime
import json
import os
import zlib

import audio
import render
import story

VOICES = ["am_michael", "af_heart", "am_fenrir", "af_bella"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", help="use a saved script instead of researching a new story")
    a = ap.parse_args()
    today = datetime.datetime.now(datetime.timezone.utc).date()
    with open("history.json") as f:
        history = json.load(f)
    if a.script:
        with open(a.script) as f:
            s = story.Script.model_validate_json(f.read())
    else:
        s = story.get_script(history)
    print("Topic:", s.topic, "|", s.source_url)
    os.makedirs("out/site", exist_ok=True)
    seed = zlib.crc32(f"{today}{s.topic}".encode())
    seconds, times = audio.make_audio(s.beats, "out/audio.wav", seed, VOICES[today.toordinal() % len(VOICES)])
    if not 8 <= seconds <= 85:
        raise RuntimeError(f"reel would be {seconds:.0f}s long")
    name = f"reel-{today}-{seed:08x}.mp4"
    render.render(dict(seconds=seconds, times=times, beats=[b.model_dump() for b in s.beats], kind=s.kind, seed=seed,
                       page="@HEYPRINTXP", source=s.source_name), "out/audio.wav", f"out/site/{name}")
    with open("out/post.json", "w") as f:
        json.dump({"file": name, "caption": story.full_caption(s)}, f, indent=1)
    if not a.script:
        history.append({"date": str(today), "topic": s.topic, "source": s.source_url})
        with open("history.json", "w") as f:
            json.dump(history, f, indent=1)
    print(f"Made out/site/{name} ({seconds:.1f}s)")


if __name__ == "__main__":
    main()
