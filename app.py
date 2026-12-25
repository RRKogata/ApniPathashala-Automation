from pathlib import Path
import time

import psycopg
import requests
import streamlit as st

from audio_generator import generate_audio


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
# CREATE DATABASE TABLE
# ==========================================

def create_table():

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


# ==========================================
# GEMINI SCRIPT GENERATOR
# ==========================================

def generate_script(topic):

    model = st.secrets["GEMINI_MODEL"].strip()

    api_key = st.secrets["GEMINI_API_KEY"].strip()

    url = (
        "https://generativelanguage.googleapis.com"
        f"/v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key": api_key
    }

    prompt = f"""
    You are a professional Computer Science
    teacher and educational content creator.

    YouTube Channel Name: Apni Pathashala

    Topic: {topic}

    Create an engaging educational
    YouTube Shorts script.

    Language Rules:

    1. Use simple Hindi and English.
    2. Write Hindi in Devanagari.
    3. Keep technical terms in English.
    4. Use natural teacher-style language.
    5. Make it easy for beginners.

    Content Rules:

    1. Target duration 30 to 60 seconds.
    2. Write 70 to 85 words.
    3. Start with an interesting hook.
    4. Explain the main concept.
    5. Include one practical example.
    6. Provide accurate information.
    7. End with a short quiz question.

    Scene Structure:

    First line: Interesting Hook
    Second line: Introduction
    Third line: Main Explanation
    Fourth line: Practical Example
    Fifth line: Conclusion and Question

    Important Instructions:

    Write exactly five spoken lines.
    Separate each line with a newline.
    Do not include scene numbers.
    Do not include headings.
    Do not include timestamps.
    Do not include emojis.
    Do not include markdown.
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

            # Automatic Retry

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

            script = "".join(
                part.get("text", "")
                for part in parts
                if not part.get("thought")
            )

            return script.strip()

    finally:

        notice.empty()


# ==========================================
# CLEAR OLD AUDIO AND VIDEO
# ==========================================

def clear_media():

    keys = (
        "audio_data",
        "audio_id",
        "audio_script",
        "movie",
        "movie_source"
    )

    for key in keys:

        st.session_state.pop(
            key, None
        )


# ==========================================
# CREATE SHORT
# ==========================================

def create_short():

    st.subheader("📝 Generate New Script")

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
            "Generating your script..."
        ):

            script = generate_script(topic)

        if not script:

            st.warning(
                "Complete script not received. "
                "Please try again."
            )

            return

        # Save Script in PostgreSQL

        try:

            result = db("""
                INSERT INTO ap_shorts
                (topic, script)
                VALUES (%s, %s)
                RETURNING id
            """, (topic, script))

        except psycopg.Error:

            st.error(
                "Database save could not be confirmed. "
                "Please copy your script."
            )

            st.code(
                script,
                language=None
            )

            return

        # Clear Previous Media

        clear_media()

        # Select Latest Script

        st.session_state.latest = result[0][0]

        st.session_state.lib_pick = result[0][0]

        st.session_state.audio_pick = result[0][0]

        st.session_state.saved = True

        st.rerun()

    # Success Message

    if st.session_state.pop(
        "saved", False
    ):

        st.success(
            "✅ Script Generated and Saved Successfully!"
        )

    # Show Latest Script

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

            word_count = len(
                script.split()
            )

            st.caption(
                f"Total Words: {word_count}"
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
                "Next Step: Open Audio Studio "
                "to generate voice."
            )


# ==========================================
# SCRIPT LIBRARY
# ==========================================

def script_library(titles):

    st.subheader("📚 Saved Scripts")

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

    with col1:

        st.write(
            f"Status: {status}"
        )

    with col2:

        st.write(
            f"Created: {date:%d-%m-%Y}"
        )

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

            db("""
                UPDATE ap_shorts
                SET script = %s
                WHERE id = %s
            """, (
                edited.strip(),
                selected
            ))

            # Remove Old Media if Script Changed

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

    s = st.session_state

    # Check Selected Script

    if (
        s.get("audio_id") != selected
        or s.get("audio_script") != script
    ):

        clear_media()

    # Script Preview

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

    st.divider()

    # Generate Audio

    if st.button(
        "🎙️ Generate Audio",
        type="primary",
        use_container_width=True
    ):

        try:

            with st.spinner(
                "Generating Voice..."
            ):

                audio = generate_audio(script)

            if not audio:

                raise ValueError(
                    "Empty audio received."
                )

            clear_media()

            # Save Audio in Session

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
        ) / (1024 * 1024)

        st.caption(
            f"Audio Size: {audio_size:.2f} MB"
        )

        st.download_button(
            label="⬇️ Download MP3",
            data=s.audio_data,
            file_name=f"audio_{selected}.mp3",
            mime="audio/mpeg",
            use_container_width=True
        )

        st.divider()

        st.success(
            "Audio is ready for video generation."
        )

        # Video Studio Button After Audio

        if (Path(__file__).parent / VIDEO).is_file():

            st.page_link(
                VIDEO,
                label="Generate Video in Video Studio",
                icon="🎬",
                use_container_width=True
            )


# ==========================================
# MAIN DASHBOARD
# ==========================================

def dashboard():

    st.title("🎓 Apni Pathashala")

    st.caption(
        "YouTube Shorts Automation | Version 1.2"
    )

    # Video Studio Main Button

    if (Path(__file__).parent / VIDEO).is_file():

        st.page_link(
            VIDEO,
            label="Open Video Studio",
            icon="🎬",
            use_container_width=True
        )

    else:

        st.error(
            "Video Studio file not found. "
            "Please check pages/Video_Studio.py"
        )

    st.divider()

    # Database Initialization

    create_table()

    rows = db("""
        SELECT id, topic, status
        FROM ap_shorts
        ORDER BY id DESC
    """)

    titles = {
        i: f"#{i} - {topic}"
        for i, topic, status in rows
    }

    total_scripts = len(rows)

    states = [
        row[2]
        for row in rows
    ]

    total_videos = states.count(
        "VIDEO_READY"
    )

    pending = states.count(
        "SCRIPT_READY"
    )

    uploaded = states.count(
        "UPLOADED"
    )

    # Dashboard Statistics

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "📝 Total Scripts",
        total_scripts
    )

    col2.metric(
        "🎬 Videos Ready",
        total_videos
    )

    col3.metric(
        "⏳ Pending Videos",
        pending
    )

    col4.metric(
        "📤 Uploaded",
        uploaded
    )

    st.divider()

    # Main Dashboard Tabs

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
# APPLICATION START
# ==========================================

try:

    dashboard()


# Configuration Error

except (KeyError, FileNotFoundError):

    st.error(
        "Configuration Error. "
        "Please check DATABASE_URL, "
        "GEMINI_API_KEY and GEMINI_MODEL "
        "in Streamlit Secrets."
    )


# Database Error

except psycopg.Error:

    st.error(
        "Database Connection Error. "
        "Please check Neon Database "
        "connection and permissions."
    )


# Gemini API Error

except requests.HTTPError as error:

    code = error.response.status_code

    messages = {

        400: (
            "Invalid Request. "
            "Check API key and request settings."
        ),

        401: (
            "Authentication Failed. "
            "Check Gemini API key."
        ),

        403: (
            "Permission Denied. "
            "Check Gemini API permissions."
        ),

        404: (
            "Model Not Found. "
            "Check GEMINI_MODEL."
        ),

        429: (
            "API Rate Limit or Quota Exceeded. "
            "Please check your usage."
        ),

        500: (
            "Gemini Internal Server Error."
        ),

        502: (
            "Gemini Bad Gateway Error."
        ),

        503: (
            "Gemini Service Unavailable. "
            "All 4 attempts failed. "
            "Please try again later."
        ),

        504: (
            "Gemini Gateway Timeout."
        )

    }

    message = messages.get(
        code,
        "Unexpected Gemini API Error."
    )

    st.error(
        f"Gemini API Error {code}: {message}"
    )


# Timeout Error

except requests.Timeout:

    st.error(
        "Gemini Request Timeout. "
        "Please try again."
    )


# Network Error

except requests.RequestException:

    st.error(
        "Unable to receive a valid response "
        "from Gemini API."
    )
