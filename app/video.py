"""FFmpeg 9:16 Reel renderer. No GPU needed.
Scenes: hook -> product (Ken Burns zoom or Wan cinematic clip) -> price/CTA.
Animated ASS subtitles, affiliate disclosure, generated royalty-free background music
(sine chord pad created by FFmpeg — no copyrighted audio)."""
import subprocess, textwrap, os
from pathlib import Path

FONT = "Noto Sans"  # Latin+Tanglish; fontconfig falls back to Noto Sans Tamil for Tamil script

def _ass_time(s):
    h, rem = divmod(s, 3600); m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"

def build_ass(lines, duration, price_text, disclosure, path, w=1080, h=1920):
    n = max(len(lines), 1)
    seg = duration / n
    events = []
    for i, line in enumerate(lines):
        wrapped = "\\N".join(textwrap.wrap(line, 24))
        events.append(f"Dialogue: 0,{_ass_time(i*seg)},{_ass_time((i+1)*seg)},Sub,,0,0,0,,{{\\fad(200,200)}}{wrapped}")
    events.append(f"Dialogue: 0,{_ass_time(duration*0.62)},{_ass_time(duration)},Price,,0,0,0,,{{\\fad(300,0)}}{price_text}")
    events.append(f"Dialogue: 0,0:00:00.00,{_ass_time(duration)},Disclosure,,0,0,0,,{disclosure}")
    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{FONT},64,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,420,1
Style: Price,{FONT},96,&H0000E5FF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,240,1
Style: Disclosure,{FONT},34,&H00DDDDDD,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,1,8,40,40,60,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n"
    Path(path).write_text(ass, encoding="utf-8")
    return path

def render_reel(image_path, out_path, lines, price_text, disclosure,
                voice_path="", cinematic_path="", duration=20, w=1080, h=1920):
    out_path = str(out_path)
    ass_path = out_path + ".ass"
    build_ass(lines, duration, price_text, disclosure, ass_path, w, h)
    inputs, filters = [], []
    # Background: blurred zoomed product image (or cinematic clip)
    if cinematic_path and os.path.exists(cinematic_path):
        inputs += ["-stream_loop", "-1", "-i", cinematic_path]
        filters.append(f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,trim=duration={duration},setpts=PTS-STARTPTS[bg]")
        vlabel = "bg"
    else:
        inputs += ["-loop", "1", "-i", image_path]
        frames = duration * 30
        filters.append(
            f"[0:v]scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},"
            f"zoompan=z='min(zoom+0.0009,1.18)':d={frames}:s={w}x{h}:fps=30,"
            f"eq=saturation=1.15[bg]")
        vlabel = "bg"
    # Generated royalty-free music pad (A major chord sines, low volume)
    music_idx = 1
    inputs += ["-f", "lavfi", "-i",
               f"sine=frequency=220:duration={duration},sine=frequency=277:duration={duration},"
               f"sine=frequency=330:duration={duration}"]
    # NOTE: lavfi multi-sine in one input is invalid; use amix of 3 inputs instead (built below)
    inputs = inputs[:-2]
    for f in (220, 277, 330):
        inputs += ["-f", "lavfi", "-i", f"sine=frequency={f}:duration={duration}"]
    filters.append(f"[1:a][2:a][3:a]amix=inputs=3:duration=first,volume=0.05,"
                   f"afade=t=in:st=0:d=1,afade=t=out:st={duration-1.5}:d=1.5[music]")
    audio_label = "music"
    if voice_path and os.path.exists(voice_path):
        inputs += ["-i", voice_path]
        filters.append(f"[4:a]aresample=44100,volume=1.0,apad,atrim=duration={duration}[voice]")
        filters.append("[voice][music]amix=inputs=2:duration=first:dropout_transition=0[aout]")
        audio_label = "aout"
    filters.append(f"[{vlabel}]ass={ass_path}[vout]")
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[vout]", "-map", f"[{audio_label}]", "-t", str(duration),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError("FFmpeg failed: " + r.stderr[-1500:])
    return out_path
