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
# UNIVERSAL AI SCRIPT GENERATOR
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

    # ======================================
    # UPDATED TEACHING STYLE PROMPT
    # ======================================

    prompt = f"""
    You are an experienced Indian teacher,
    subject expert and educational content
    creator for a YouTube channel.

    Channel Name: Apni Pathashala

    Topic: {topic}

    Your task is to generate a high-quality
    educational YouTube Shorts script.

    =====================================
    SUBJECT RULES
    =====================================

    Automatically understand the subject
    and category of the given topic.

    Support all educational subjects including:

    Computer Science
    Programming
    Web Development
    Artificial Intelligence
    Data Science
    Cyber Security
    Science
    Physics
    Chemistry
    Biology
    Mathematics
    History
    Geography
    Economics
    Business
    General Knowledge
    Technology
    Education
    Interesting Facts

    Adapt the explanation to the requested
    topic and its intended audience.

    =====================================
    LANGUAGE RULES
    =====================================

    1. Use natural Hindi and English
       mixed classroom teaching language.

    2. Write all Hindi words in
       Devanagari script.

    3. Write English technical terms
       in their original English spelling.

    4. Never write Hindi words using
       Roman English characters.

    5. Use simple English words commonly
       spoken by Indian teachers.

    6. Capitalize important English
       educational terms naturally.

    7. Do not convert English technical
       terms into Hindi phonetic spellings.

    8. Avoid unnecessarily difficult
       Hindi vocabulary.

    9. Maintain correct Hindi grammar.

    10. Do not force English words where
        simple Hindi sounds more natural.

    11. Maintain a professional,
        friendly and natural teacher voice.

    12. Make every sentence easy
        for students to understand.

    =====================================
    CONTENT RULES
    =====================================

    1. Target duration 30 to 60 seconds.

    2. Target 70 to 90 words in total.

    3. Generate exactly five spoken sentences.

    4. Write each sentence on a separate line.

    5. Explain the topic from basic level.

    6. Include a practical example
       wherever appropriate.

    7. Explain the purpose or working
       of the concept.

    8. Provide factually accurate information.

    9. Avoid invented facts, statistics
       and unsupported claims.

    10. End with an interesting question
        related to the topic.

    11. Keep all five sentences focused
        on the requested topic.

    12. Avoid unnecessary repetition.

    =====================================
    SCRIPT STRUCTURE
    =====================================

    Sentence 1:
    Introduce the topic naturally.

    Sentence 2:
    Explain the definition or main concept.

    Sentence 3:
    Explain its purpose or working.

    Sentence 4:
    Give a practical or relatable example.

    Sentence 5:
    End with an interesting question
    ending with a question mark.

    =====================================
    REFERENCE WRITING STYLE
    =====================================

    Python एक Popular Programming Language है।

    Python का Use Data Analysis में किया जाता है।

    Computer में CPU और RAM का महत्वपूर्ण योगदान होता है।

    Artificial Intelligence का उपयोग Automation में होता है।

    क्या आप जानते हैं कि Python को सीखना इतना आसान क्यों है?

    The above examples demonstrate the
    required language and writing style.

    Do not copy unrelated information
    from these examples.

    Generate all five sentences according
    to the actual requested topic.

    =====================================
    CORRECT WRITING EXAMPLES
    =====================================

    Computer का Use
    Data को Store करना
    Application को Run करना
    Programming Language
    Memory में Data
    Internet की मदद से
    Software को Install करना
    Machine Learning का Use
    Python एक Programming Language है।
    RAM एक Temporary Memory है।
    CPU को Computer का Brain कहा जाता है।

    =====================================
    INCORRECT WRITING EXAMPLES
    =====================================

    Computer ka use
    Data ko store karna
    Application ko run karna
    Python ek programming language hai
    कंप्यूटर का यूज़
    पाइथन प्रोग्रामिंग लैंग्वेज
    Artificial Intelligence ka upyog

    =====================================
    FINAL OUTPUT RULES
    =====================================

    Return only the final spoken script.

    Exactly five non-empty lines.
    One sentence in each line.

    No headings.
    No introduction labels.
    No numbering.
    No bullet points.
    No timestamps.
    No emojis.
    No hashtags.
    No markdown.
    No scene labels.
    No quotation marks around the script.
    No pronunciation instructions.
    No extra explanations.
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

    # ======================================
    # AUTOMATIC RETRY SYSTEM
    # ======================================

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

            # Remove Empty Lines

            lines = [
                line.strip()
                for line in raw_script.splitlines()
                if line.strip()
            ]

            # Validate Five Lines

            if len(lines) != 5:

                return ""

            script = "\n".join(lines)

            return script

    finally:

        notice.empty()


# ==========================================
# CLEAR PREVIOUS AUDIO AND VIDEO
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

        # Generate Script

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

        # Save Script in PostgreSQL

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
                "Database save could not be confirmed. "
                "Please copy your script."
            )

            st.code(
                script,
                language=None
            )

            return

        # Clear Old Media

        clear_media()

        # Select Newly Generated Script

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

    # Display Generated Script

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

            line_count = len([
                line
                for line in script.splitlines()
                if line.strip()
            ])

            col1, col2 = st.columns(2)

            col1.metric(
                "Total Words",
                word_count
            )

            col2.metric(
                "Total Lines",
                line_count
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

    # Script Editor

    edited = st.text_area(
        "Edit Script",
        value=script,
        height=300,
        key=f"edit_{selected}"
    )

    word_count = len(
        edited.split()
    )

    st.caption(
        f"Total Words: {word_count}"
    )

    col3, col4 = st.columns(2)

    # Save Updated Script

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

            # Clear Media if Script Changed

            if (
                st.session_state.get(
                    "audio_id"
                ) == selected
                and edited.strip() != script
            ):

                clear_media()

            st.session_state.updated = True

            st.rerun()

    # Download Script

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

    # Original Display Script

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
        "English pronunciation is handled "
        "by the Audio Generator."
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

            # Save Audio in Current Session

            s.audio_data = audio

            # Keep Original Display Script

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

        # Audio Download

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

        # Video Studio Button

        video_file = (
            Path(__file__).parent / VIDEO
        )

        if video_file.is_file():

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
        "YouTube Shorts Automation | Version 1.3"
    )

    # Video Studio Main Button

    video_file = (
        Path(__file__).parent / VIDEO
    )

    if video_file.is_file():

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
# PAGE NAVIGATION
# ==========================================

def main():

    pages = [

        st.Page(
            dashboard,
            title="Dashboard",
            icon="🏠",
            default=True
        )

    ]

    video_path = (
        Path(__file__).parent / VIDEO
    )

    if video_path.is_file():

        pages.append(

            st.Page(
                VIDEO,
                title="Video Studio",
                icon="🎬"
            )

        )

    navigation = st.navigation(pages)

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
            "Please check Gemini usage."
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
