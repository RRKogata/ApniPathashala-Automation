from pathlib import Path
import time
import hashlib

import psycopg
import requests
import streamlit as st

from audio_generator import generate_audio
import youtube_studio as yt


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Apni Pathashala",
    page_icon="🎓",
    layout="wide"
)

VIDEO = "pages/Video_Studio.py"


# ==========================================
# DATABASE CONNECTION
# ==========================================

def db(sql, args=()):

    with psycopg.connect(
        st.secrets["DATABASE_URL"],
        connect_timeout=15
    ) as conn:

        cur = conn.execute(sql, args)

        if cur.description:
            return cur.fetchall()

        return []


# ==========================================
# AI SCRIPT GENERATOR
# ==========================================

def generate_script(topic):

    model = st.secrets[
        "GEMINI_MODEL"
    ].strip()

    api_key = st.secrets[
        "GEMINI_API_KEY"
    ].strip()

    url = (
        "https://generativelanguage.googleapis.com"
        f"/v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key": api_key
    }

    prompt = f"""
    You are an experienced Indian teacher
    and educational content creator.

    Channel Name: Apni Pathashala

    Topic: {topic}

    Generate a YouTube Shorts educational script.

    Support all educational subjects.

    LANGUAGE RULES:

    1. Use natural Hindi and English mixed language.

    2. Write Hindi words in Devanagari script.

    3. Keep English technical terms in English.

    4. Never write Hindi words in Roman English.

    5. Use simple English words commonly
       spoken by Indian teachers.

    6. Keep English educational terms
       naturally capitalized.

    7. Avoid difficult Hindi vocabulary.

    8. Maintain natural classroom teaching style.

    REFERENCE WRITING STYLE:

    Python एक Popular Programming Language है।

    Python का Use Data Analysis में किया जाता है।

    Computer में CPU और RAM का महत्वपूर्ण योगदान होता है।

    Artificial Intelligence का उपयोग Automation में होता है।

    क्या आप जानते हैं कि Python को सीखना इतना आसान क्यों है?

    Follow the language style only.

    Generate every sentence according
    to the requested topic.

    CONTENT RULES:

    Target 70 to 90 words.

    Target duration 30 to 60 seconds.

    Generate exactly five spoken sentences.

    First line: Introduction

    Second line: Definition

    Third line: Purpose or Working

    Fourth line: Practical Example

    Fifth line: Interesting Question

    Use accurate information.

    Include relatable examples.

    Avoid unnecessary repetition.

    OUTPUT RULES:

    Exactly five non-empty lines.
    One sentence per line.

    No headings.
    No numbering.
    No timestamps.
    No emojis.
    No hashtags.
    No markdown.
    No scene labels.
    No additional explanations.

    Return only the spoken script.
    """

    data = {
        "contents": [
            {
                "parts": [
                    {
                        "text": prompt
                    }
                ]
            }
        ]
    }

    notice = st.empty()

    try:

        for attempt in range(4):

            response = requests.post(
                url,
                headers=headers,
                json=data,
                timeout=(10, 60)
            )

            code = response.status_code

            if (
                code in (500, 502, 503, 504)
                and attempt < 3
            ):

                wait = 2 ** (attempt + 1)

                notice.warning(
                    f"Gemini Server Busy. "
                    f"Retrying in {wait} seconds... "
                    f"({attempt + 1}/3)"
                )

                time.sleep(wait)

                continue

            response.raise_for_status()

            result = response.json()

            candidates = result.get(
                "candidates", []
            )

            if not candidates:
                return ""

            if candidates[0].get(
                "finishReason"
            ) != "STOP":

                return ""

            parts = candidates[0].get(
                "content", {}
            ).get("parts", [])

            raw_script = "".join(
                part.get("text", "")
                for part in parts
                if not part.get("thought")
            )

            lines = [
                line.strip()
                for line in raw_script.splitlines()
                if line.strip()
            ]

            if len(lines) != 5:
                return ""

            return "\n".join(lines)

    finally:

        notice.empty()


# ==========================================
# CLEAR CURRENT SESSION MEDIA
# ==========================================

def clear_media():

    keys = (
        "audio_data",
        "audio_id",
        "audio_script",
        "movie",
        "movie_source",
        "saved_media",
        "registered_clip",
        "motion_report",
        "cue_preview"
    )

    for key in keys:

        st.session_state.pop(
            key,
            None
        )


# ==========================================
# CREATE SHORT
# ==========================================

def create_short():

    st.subheader("📝 Generate New Script")

    st.caption(
        "Hindi + English Educational Script Generator"
    )

    with st.form("create"):

        topic = st.text_input(
            "Enter Topic",
            placeholder="What is Python Programming?",
            max_chars=200
        ).strip()

        submit = st.form_submit_button(
            "🚀 Generate Script",
            type="primary",
            use_container_width=True
        )

    if submit:

        if not topic:

            st.warning(
                "Please enter a topic."
            )

            return

        with st.spinner(
            "Generating Educational Script..."
        ):

            script = generate_script(topic)

        if not script:

            st.warning(
                "Complete five-line script "
                "not received. Please try again."
            )

            return

        try:

            result = db("""
                INSERT INTO ap_shorts
                (topic, script)
                VALUES (%s, %s)
                RETURNING id
            """, (
                topic,
                script
            ))

        except psycopg.Error:

            st.error(
                "Database save could not be confirmed."
            )

            st.code(
                script,
                language=None
            )

            return

        clear_media()

        st.session_state.latest = result[0][0]

        st.session_state.lib_pick = result[0][0]

        st.session_state.audio_pick = result[0][0]

        st.session_state.saved = True

        st.rerun()

    if st.session_state.pop(
        "saved", False
    ):

        st.success(
            "✅ Script Generated and Saved Successfully!"
        )

    if "latest" in st.session_state:

        result = db("""
            SELECT topic, script
            FROM ap_shorts
            WHERE id = %s
        """, (
            st.session_state.latest,
        ))

        if result:

            topic, script = result[0]

            st.divider()

            st.subheader(
                "📄 Generated Script"
            )

            st.write(topic)

            st.text(script)

            col1, col2 = st.columns(2)

            col1.metric(
                "Total Words",
                len(script.split())
            )

            col2.metric(
                "Total Lines",
                len(script.splitlines())
            )

            st.download_button(
                label="⬇️ Download Script",
                data=script,
                file_name="generated_script.txt",
                mime="text/plain",
                key="latest_dl",
                use_container_width=True
            )

            st.info(
                "Next Step: Open Audio Studio."
            )


# ==========================================
# SCRIPT LIBRARY
# ==========================================

def script_library(titles):

    st.subheader("📚 Script Library")

    if not titles:

        st.info(
            "No scripts available."
        )

        return

    selected = st.selectbox(
        "Select Script",
        list(titles),
        format_func=titles.get,
        key="lib_pick"
    )

    result = db("""
        SELECT script, status, created_at
        FROM ap_shorts
        WHERE id = %s
    """, (selected,))

    if not result:

        st.warning(
            "Script not found."
        )

        return

    script, status, date = result[0]

    col1, col2 = st.columns(2)

    col1.write(
        f"Status: {status}"
    )

    col2.write(
        f"Created: {date:%d-%m-%Y}"
    )

    # Protect Uploaded Script

    if status == "UPLOADED":

        st.text(script)

        st.info(
            "This script has already been uploaded."
        )

        st.download_button(
            "Download Script",
            script,
            f"script_{selected}.txt",
            "text/plain",
            key="lib_dl"
        )

        return

    # Script Editor

    edited = st.text_area(
        "Edit Script",
        value=script,
        height=300,
        key=f"edit_{selected}"
    )

    st.caption(
        f"Total Words: {len(edited.split())}"
    )

    col3, col4 = st.columns(2)

    with col3:

        if st.button(
            "💾 Save Changes",
            disabled=not edited.strip(),
            use_container_width=True
        ):

            updated = db("""
                UPDATE ap_shorts

                SET script = %s,
                    status = 'SCRIPT_READY'

                WHERE id = %s

                AND status <> 'UPLOADED'

                AND NOT EXISTS
                (
                    SELECT 1
                    FROM ap_youtube

                    WHERE short_id = %s

                    AND phase IN
                    (
                        'SENDING',
                        'CHECK',
                        'UPLOADED'
                    )
                )

                AND script <> %s

                RETURNING id

            """, (
                edited.strip(),
                selected,
                selected,
                edited.strip()
            ))

            if not updated:

                st.info(
                    "No changes saved. "
                    "Check script or upload history."
                )

                return

            if (
                st.session_state.get(
                    "audio_id"
                ) == selected
                and edited.strip() != script
            ):

                clear_media()

            st.session_state.updated = True

            st.rerun()

    with col4:

        st.download_button(
            label="⬇️ Download Script",
            data=edited,
            file_name=f"script_{selected}.txt",
            mime="text/plain",
            key="lib_dl",
            use_container_width=True
        )

    if st.session_state.pop(
        "updated", False
    ):

        st.success(
            "✅ Script Updated Successfully!"
        )


# ==========================================
# AUDIO STUDIO
# ==========================================

def audio_studio(titles):

    st.subheader("🎙️ Audio Studio")

    if not titles:

        st.info(
            "Please generate a script first."
        )

        return

    s = st.session_state

    if (
        "audio_pick" not in s
        and s.get("audio_id") in titles
    ):

        s.audio_pick = s.audio_id

    selected = st.selectbox(
        "Select Script for Audio",
        list(titles),
        format_func=titles.get,
        key="audio_pick"
    )

    result = db("""
        SELECT script
        FROM ap_shorts
        WHERE id = %s
    """, (selected,))

    if not result:

        st.warning(
            "Script not found."
        )

        return

    script = result[0][0]

    if (
        s.get("audio_id") != selected
        or s.get("audio_script") != script
    ):

        clear_media()

    st.write("Selected Script")

    st.text(script)

    st.caption(
        f"Total Words: {len(script.split())}"
    )

    st.divider()

    # Voice Settings

    st.subheader("⚙️ Voice Settings")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Language",
        "Hindi"
    )

    col2.metric(
        "Voice",
        "Madhur"
    )

    col3.metric(
        "Gender",
        "Male"
    )

    st.info(
        "AI Pronunciation Correction Enabled"
    )

    st.divider()

    # Generate Audio

    if st.button(
        "🎙️ Generate Audio",
        type="primary",
        use_container_width=True
    ):

        try:

            with st.spinner(
                "Preparing Pronunciation "
                "and Generating Voice..."
            ):

                audio = generate_audio(script)

            if not audio:

                raise ValueError(
                    "Empty audio received."
                )

            clear_media()

            s.audio_data = audio

            s.audio_script = script

            s.audio_id = selected

            st.success(
                "✅ Audio Generated Successfully!"
            )

        except Exception as error:

            st.error(
                f"Audio Generation Error: "
                f"{type(error).__name__}"
            )

    # Audio Preview

    if s.get("audio_data"):

        st.divider()

        st.subheader("🔊 Audio Preview")

        st.audio(
            s.audio_data,
            format="audio/mpeg"
        )

        audio_size = len(
            s.audio_data
        ) / 1048576

        st.caption(
            f"MP3 Size: {audio_size:.2f} MB"
        )

        st.download_button(
            label="⬇️ Download MP3",
            data=s.audio_data,
            file_name=f"audio_{selected}.mp3",
            mime="audio/mpeg",
            use_container_width=True
        )

        st.success(
            "Audio is ready for Video Generation."
        )

        if (
            Path(__file__).parent / VIDEO
        ).is_file():

            st.page_link(
                video_page,
                label="Generate Video in Video Studio",
                icon="🎬",
                use_container_width=True
            )


# ==========================================
# REGISTER GENERATED VIDEO
# ==========================================

def register_current():

    s = st.session_state

    src = s.get("movie_source")

    if (
        s.get("movie")
        and s.get("audio_id")
        and src
        and src[:2] == (
            s.get("audio_script"),
            s.get("audio_data")
        )
    ):

        fingerprint = hashlib.sha256(
            s.movie
        ).hexdigest()

        if s.get("registered_clip") != (
            s.audio_id,
            fingerprint
        ):

            yt.register(
                db,
                s.audio_id,
                s.audio_script,
                fingerprint
            )

            s.registered_clip = (
                s.audio_id,
                fingerprint
            )

        return True

    return False


# ==========================================
# MAIN DASHBOARD
# ==========================================

def dashboard():

    register_current()

    st.title("🎓 Apni Pathashala")

    st.caption(
        "YouTube Shorts Automation | Phase 4.1"
    )

    # Navigation Buttons

    col1, col2 = st.columns(2)

    with col1:

        if (
            Path(__file__).parent / VIDEO
        ).is_file():

            st.page_link(
                video_page,
                label="Open Video Studio",
                icon="🎬",
                use_container_width=True
            )

        else:

            st.error(
                "pages/Video_Studio.py not found."
            )

    with col2:

        st.page_link(
            youtube_page,
            label="Open YouTube Studio",
            icon="📤",
            use_container_width=True
        )

    st.divider()

    # Dashboard Statistics

    rows = db("""
        SELECT id, topic, status
        FROM ap_shorts
        ORDER BY id DESC
    """)

    titles = {

        i: f"#{i} - {topic}"

        for i, topic, status in rows

    }

    states = [
        row[2]
        for row in rows
    ]

    total_scripts = len(rows)

    total_videos = states.count(
        "VIDEO_READY"
    )

    pending = states.count(
        "SCRIPT_READY"
    )

    uploaded = states.count(
        "UPLOADED"
    )

    rejected = states.count(
        "REJECTED"
    )

    upload_pending = db("""
        SELECT COUNT(*)
        FROM ap_youtube
        WHERE phase IN
        (
            'CHECK',
            'SENDING'
        )
    """)[0][0]

    # Statistics Cards

    a, b, c, d = st.columns(4)

    a.metric(
        "📝 Total Scripts",
        total_scripts
    )

    b.metric(
        "🎬 Videos Ready",
        total_videos
    )

    c.metric(
        "⏳ Pending Videos",
        pending
    )

    d.metric(
        "📤 Uploaded",
        uploaded
    )

    st.caption(
        f"Rejected: {rejected} | "
        f"Upload Pending Verification: {upload_pending}"
    )

    st.divider()

    # Dashboard Tabs

    tab1, tab2, tab3 = st.tabs([
        "➕ Create Short",
        "📚 Script Library",
        "🎙️ Audio Studio"
    ])

    with tab1:

        create_short()

    with tab2:

        script_library(titles)

    with tab3:

        audio_studio(titles)

    st.divider()

    st.caption(
        "Apni Pathashala | R R Kogata"
    )


# ==========================================
# VIDEO STUDIO PAGE
# ==========================================

def video_screen():

    from pages.Video_Studio import show

    show()

    if register_current():

        st.divider()

        st.success(
            "Video is ready for YouTube Review."
        )

        st.page_link(
            youtube_page,
            label="Review in YouTube Studio",
            icon="📤",
            use_container_width=True
        )


# ==========================================
# YOUTUBE STUDIO PAGE
# ==========================================

def open_youtube():

    register_current()

    yt.page(db)


# ==========================================
# PAGE REGISTRATION
# ==========================================

youtube_page = st.Page(
    open_youtube,
    title="YouTube Studio",
    icon="📤",
    url_path="YouTube"
)

video_page = st.Page(
    video_screen,
    title="Video Studio",
    icon="🎬",
    url_path="Video_Studio"
)


# ==========================================
# MAIN APPLICATION
# ==========================================

def main():

    # YouTube OAuth Callback

    yt.callback()

    # Create Database Table

    db("""
        CREATE TABLE IF NOT EXISTS ap_shorts
        (
            id BIGSERIAL PRIMARY KEY,

            topic TEXT NOT NULL,

            script TEXT NOT NULL,

            status TEXT NOT NULL
                DEFAULT 'SCRIPT_READY',

            created_at TIMESTAMPTZ
                DEFAULT NOW()
        )
    """)

    # YouTube Database

    yt.init(db)

    # Register Dashboard

    pages = [

        st.Page(
            dashboard,
            title="Dashboard",
            icon="🏠",
            default=True
        )

    ]

    # Register Video Studio

    video_path = (
        Path(__file__).parent / VIDEO
    )

    if video_path.is_file():

        pages.append(
            video_page
        )

    # Register YouTube Studio

    pages.append(
        youtube_page
    )

    # Register Media Library

    media_path = (
        Path(__file__).parent
        / "media_library.py"
    )

    if media_path.is_file():

        import media_library

        media_library.mount(
            db,
            pages,
            youtube_page
        )

    else:

        st.sidebar.warning(
            "media_library.py missing. "
            "Media Library and 15-day "
            "cleanup are currently disabled."
        )

        navigation = st.navigation(
            pages
        )

        navigation.run()


# ==========================================
# APPLICATION START
# ==========================================

try:

    main()


# Configuration Error

except (KeyError, FileNotFoundError):

    st.error(
        "Configuration Error. "
        "Please check Streamlit Secrets."
    )


# Database Error

except psycopg.Error:

    st.error(
        "Database Error. "
        "Please check Neon Database "
        "connection and permissions."
    )


# Gemini API Error

except requests.HTTPError as error:

    code = error.response.status_code

    messages = {

        400: (
            "Invalid Request. "
            "Check Gemini API Key."
        ),

        401: (
            "Authentication Failed."
        ),

        403: (
            "Permission Denied."
        ),

        404: (
            "Gemini Model Not Found."
        ),

        429: (
            "API Rate Limit or Quota Exceeded."
        ),

        500: (
            "Gemini Internal Server Error."
        ),

        502: (
            "Gemini Bad Gateway Error."
        ),

        503: (
            "Gemini Service Unavailable. "
            "Please try again later."
        ),

        504: (
            "Gemini Gateway Timeout."
        )

    }

    message = messages.get(
        code,
        "Unexpected API Error."
    )

    st.error(
        f"API Error {code}: {message}"
    )


# Timeout Error

except requests.Timeout:

    st.error(
        "API Request Timeout."
    )


# Network Error

except requests.RequestException:

    st.error(
        "Unable to connect to API."
    )
