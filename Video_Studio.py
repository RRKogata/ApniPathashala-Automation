import subprocess
import tempfile
from pathlib import Path

import streamlit as st


# ==========================================
# TIME FORMAT
# ==========================================

def stamp(seconds):

    n = round(seconds * 100)

    return (
        f"{n // 360000}:"
        f"{n // 6000 % 60:02}:"
        f"{n // 100 % 60:02}."
        f"{n % 100:02}"
    )


# ==========================================
# AUTOMATIC SUBTITLE GENERATION
# ==========================================

def captions(script, duration):

    text = script.translate(
        str.maketrans({
            "\\": " ",
            "{": "(",
            "}": ")"
        })
    )

    words = text.split()

    if not words:

        raise ValueError(
            "Script is empty."
        )

    ass = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Noto Sans,80,&H00FFFFFF,&H00FFFFFF,&H001D1009,&H00000000,-1,0,0,0,100,100,0,0,1,1,0,5,105,165,0,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""

    def line(start, end, style, content):

        return (
            f"Dialogue: 0,{stamp(start)},"
            f"{stamp(end)},Default,,0,0,0,,"
            f"{{{style}}}{content}\n"
        )

    # Channel Branding

    ass += line(
        0,
        duration,
        r"\pos(510,320)\fs49\c&HDAE744&",
        "APNI PATHASHALA"
    )

    # Author Name

    ass += line(
        0,
        duration,
        r"\pos(510,1430)\fs42",
        "R R Kogata"
    )

    # Divide Script Into Caption Groups

    count = (len(words) + 5) // 6

    for i in range(count):

        a = round(
            i * len(words) / count
        )

        b = round(
            (i + 1) * len(words) / count
        )

        start = duration * a / len(words)

        end = duration * b / len(words)

        # Caption Counter

        ass += line(
            start,
            end,
            r"\pos(510,630)\fs48\c&H62CEFF&",
            f"{i + 1:02} / {count:02}"
        )

        # Animated Text

        ass += line(
            start,
            end,
            r"\move(510,955,510,915,0,250)\fad(120,70)",
            " ".join(words[a:b])
        )

    return ass


# ==========================================
# VIDEO RENDERING
# ==========================================

def render(script, audio):

    with tempfile.TemporaryDirectory() as folder:

        root = Path(folder)

        # Save Audio

        audio_path = root / "voice.mp3"

        audio_path.write_bytes(audio)

        # Get Audio Duration

        duration = float(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    "voice.mp3"
                ],
                cwd=root,
                timeout=15
            )
        )

        # Validate Audio Duration

        if not 0 < duration <= 180:

            raise ValueError(
                "Audio must be between "
                "0 and 180 seconds."
            )

        # Generate Subtitles

        subtitle_path = root / "text.ass"

        subtitle_path.write_text(
            captions(script, duration),
            encoding="utf-8"
        )

        # FFmpeg Video Generation

        subprocess.run(
            [
                "ffmpeg",

                "-v",
                "error",

                "-nostdin",

                "-filter_threads",
                "1",

                "-f",
                "lavfi",

                "-i",
                (
                    "color=c=0x102040:"
                    "s=1080x1920:"
                    f"r=30:d={duration}"
                ),

                "-i",
                "voice.mp3",

                "-vf",
                (
                    "drawbox=x=100:y=525:"
                    "w=820:h=710:"
                    "color=0x1B325B:t=fill,"
                    "drawbox=x=100:y=525:"
                    "w=820:h=8:"
                    "color=0x44E7DA:t=fill,"
                    "ass=text.ass"
                ),

                "-c:v",
                "libx264",

                "-threads",
                "2",

                "-preset",
                "ultrafast",

                "-crf",
                "21",

                "-pix_fmt",
                "yuv420p",

                "-c:a",
                "aac",

                "-ar",
                "44100",

                "-ac",
                "2",

                "-movflags",
                "+faststart",

                "-shortest",

                "short.mp4"
            ],

            cwd=root,
            check=True,
            timeout=300,
            capture_output=True
        )

        # Return Final Video

        video_path = root / "short.mp4"

        return video_path.read_bytes()


# ==========================================
# VIDEO STUDIO DASHBOARD
# ==========================================

st.title("🎬 Video Studio")

st.caption(
    "Apni Pathashala | Automatic Shorts Generator"
)

st.divider()

s = st.session_state


# ==========================================
# CHECK AUDIO AND SCRIPT
# ==========================================

if (
    not s.get("audio_data")
    or not s.get("audio_script")
):

    st.info(
        "Please generate audio in Audio Studio "
        "and return using the sidebar."
    )

    st.stop()


# ==========================================
# SCRIPT PREVIEW
# ==========================================

st.subheader("📝 Selected Script")

st.write(s.audio_script)

st.divider()


# ==========================================
# AUDIO PREVIEW
# ==========================================

st.subheader("🎙️ Audio Preview")

st.audio(
    s.audio_data,
    format="audio/mpeg"
)

st.divider()


# ==========================================
# VIDEO SETTINGS
# ==========================================

st.subheader("⚙️ Video Settings")

col1, col2, col3 = st.columns(3)

col1.metric(
    "Resolution",
    "1080x1920"
)

col2.metric(
    "Frame Rate",
    "30 FPS"
)

col3.metric(
    "Format",
    "MP4"
)

st.divider()


# ==========================================
# GENERATE VIDEO
# ==========================================

source = (
    s.audio_script,
    s.audio_data
)

if st.button(
    "🎬 Generate Short Video",
    type="primary",
    use_container_width=True
):

    try:

        with st.spinner(
            "Generating your Short Video..."
        ):

            s.movie = render(*source)

            s.movie_source = source

        st.success(
            "✅ Video Generated Successfully!"
        )

    except FileNotFoundError:

        st.error(
            "FFmpeg or FFprobe not found. "
            "Please check packages.txt."
        )

    except subprocess.TimeoutExpired:

        st.error(
            "Video rendering timeout. "
            "Please try a shorter script."
        )

    except subprocess.CalledProcessError as error:

        st.error(
            "Video rendering failed."
        )

        error_message = (
            error.stderr or b""
        ).decode(
            errors="replace"
        )

        st.code(
            error_message[-500:]
        )

    except ValueError as error:

        st.error(
            str(error)
        )


# ==========================================
# VIDEO PREVIEW AND DOWNLOAD
# ==========================================

if (
    s.get("movie_source") == source
    and s.get("movie")
):

    st.divider()

    st.subheader("🎥 Video Preview")

    st.video(
        s.movie
    )

    video_size = len(
        s.movie
    ) / (1024 * 1024)

    st.caption(
        f"Video Size: {video_size:.2f} MB"
    )

    st.download_button(
        label="⬇️ Download Short Video",
        data=s.movie,
        file_name="ApniPathashala.mp4",
        mime="video/mp4",
        use_container_width=True
    )


st.divider()

st.caption(
    "Apni Pathashala | R R Kogata"
)
