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

    api_key = st.secrets["GEMINI_API_KEY"].strip()

    model = st.secrets["GEMINI_MODEL"].strip()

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

    delays = (2, 4, 8)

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
                and attempt < len(delays)
            ):

                wait = delays[attempt]

                notice.warning(
                    f"Gemini Server Busy (HTTP {code}). "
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
# CREATE SHORT
# ==========================================

def create_short():

    st.subheader("Generate New Script")

    with st.form("new_script"):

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

        else:

            with st.spinner(
                "Generating your script..."
            ):

                script = generate_script(topic)

            if script:

                st.session_state["draft"] = (
                    topic,
                    script
                )

            else:

                st.warning(
                    "Complete script not received. "
                    "Please try again."
                )

    # Save Generated Script

    if "draft" in st.session_state:

        topic, script = st.session_state["draft"]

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

        del st.session_state["draft"]

        st.session_state["latest"] = result[0][0]

        st.session_state["just_saved"] = True

        st.rerun()

    # Success Message

    if st.session_state.pop(
        "just_saved", False
    ):

        st.success(
            "✅ Script Generated and Saved Successfully!"
        )

    # Display Latest Script

    if "latest" in st.session_state:

        result = db("""
            SELECT topic, script
            FROM ap_shorts
            WHERE id = %s
        """, (
            st.session_state["latest"],
        ))

        if result:

            st.divider()

            st.subheader(
                "📝 Generated Script"
            )

            st.write(
                result[0][0]
            )

            st.text(
                result[0][1]
            )

            word_count = len(
                result[0][1].split()
            )

            st.caption(
                f"Total Words: {word_count}"
            )

            st.download_button(
                label="⬇️ Download Script",
                data=result[0][1],
                file_name="generated_script.txt",
                mime="text/plain",
                key="latest_download"
            )


# ==========================================
# SCRIPT LIBRARY
# ==========================================

def script_library(rows):

    st.subheader("📚 Saved Scripts")

    if not rows:

        st.info(
            "No scripts available."
        )

        return

    titles = {
        i: f"#{i} - {topic}"
        for i, topic, status in rows
    }

    selected = st.selectbox(
        "Select Script",
        list(titles),
        format_func=titles.get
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

    saved_script = result[0][0]

    status = result[0][1]

    created_at = result[0][2]

    col1, col2 = st.columns(2)

    with col1:

        st.write(
            f"Status: {status}"
        )

    with col2:

        st.write(
            f"Created: {created_at.strftime('%d-%m-%Y')}"
        )

    edited_script = st.text_area(
        "Edit Script",
        value=saved_script,
        height=300,
        key=f"script_{selected}"
    )

    st.caption(
        f"Total Words: {len(edited_script.split())}"
    )

    col3, col4 = st.columns(2)

    with col3:

        if st.button(
            "💾 Save Changes",
            disabled=not edited_script.strip(),
            use_container_width=True
        ):

            db("""
                UPDATE ap_shorts
                SET script = %s
                WHERE id = %s
            """, (
                edited_script.strip(),
                selected
            ))

            st.success(
                "Script Updated Successfully!"
            )

    with col4:

        st.download_button(
            label="⬇️ Download Script",
            data=edited_script,
            file_name=f"script_{selected}.txt",
            mime="text/plain",
            key="library_download",
            use_container_width=True
        )


# ==========================================
# DASHBOARD
# ==========================================
def audio_studio(rows):

    st.subheader("🎙️ Audio Studio")

    if not rows:

        st.info("Please generate a script first.")

        return

    titles = {
        i: f"#{i} - {topic}"
        for i, topic, status in rows
    }

    selected = st.selectbox(
        "Select Script for Audio",
        list(titles),
        format_func=titles.get,
        key="audio_script_select"
    )

    result = db("""
        SELECT script
        FROM ap_shorts
        WHERE id = %s
    """, (selected,))

    if not result:

        st.warning("Script not found.")

        return

    script = result[0][0]

    st.write("Selected Script")

    st.text(script)

    st.info(
        "Voice: Hindi Male | Madhur Neural"
    )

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

                st.session_state["audio_data"] = audio

                st.session_state["audio_id"] = selected

                st.session_state["audio_script"] = script

            st.success(
                "Audio Generated Successfully!"
            )

        except Exception as error:

            st.error(
                f"Audio Generation Error: "
                f"{type(error).__name__}"
            )

    if (
        "audio_data" in st.session_state
        and st.session_state.get("audio_id") == selected
        and st.session_state.get("audio_script") == script
    ):

        audio = st.session_state["audio_data"]

        st.subheader("🔊 Audio Preview")

        st.audio(
            audio,
            format="audio/mpeg"
        )

        st.download_button(
            label="⬇️ Download MP3",
            data=audio,
            file_name=f"audio_{selected}.mp3",
            mime="audio/mpeg",
            use_container_width=True
        )

def dashboard():

    st.title("🎓 Apni Pathashala")

    st.caption(
        "YouTube Shorts Automation | Version 1.1"
    )

    create_table()

    rows = db("""
        SELECT id, topic, status
        FROM ap_shorts
        ORDER BY id DESC
    """)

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

    tab1, tab2, tab3 = st.tabs([
        "➕ Create Short",
        "📚 Script Library",
        "🎙️ Audio Studio"
    ])

    with tab1:

        create_short()

    with tab2:

        script_library(rows)

    with tab3:

        audio_studio(rows)

    st.divider()

    st.caption(
        "Apni Pathashala | R R Kogata"
    )


# ==========================================
# APPLICATION START
# ==========================================

try:

    dashboard()

except (KeyError, FileNotFoundError):

    st.error(
        "Please check Streamlit Secrets."
    )

except psycopg.Error:

    st.error(
        "Database Connection Error."
    )

except requests.HTTPError as error:

    code = error.response.status_code

    st.error(
        f"Gemini API Error {code}"
    )

except requests.Timeout:

    st.error(
        "Gemini Request Timeout."
    )

except requests.RequestException:

    st.error(
        "Gemini Connection Error."
    )

# Database Error

except psycopg.Error:

    st.error(
        "Database Error. "
        "Please check Neon connection "
        "and database permissions."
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
            "Check your Gemini API key."
        ),

        403: (
            "Permission Denied. "
            "Check Gemini API permissions."
        ),

        404: (
            "Model Not Found. "
            "Check GEMINI_MODEL in Secrets."
        ),

        429: (
            "API Rate Limit or Quota Exceeded. "
            "Check your Gemini usage."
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
