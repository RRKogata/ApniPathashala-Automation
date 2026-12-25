import streamlit as st
import psycopg
import requests
import time

# Page Configuration

st.set_page_config(
    page_title="Apni Pathashala",
    page_icon="🎓",
    layout="wide"
)


# Database Connection

def db(sql, args=()):

    with psycopg.connect(
        st.secrets["DATABASE_URL"],
        connect_timeout=10
    ) as conn:

        cur = conn.execute(sql, args)

        if cur.description:
            return cur.fetchall()

        return []


# Create Database Table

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


# Gemini Script Generation

def generate_script(topic):

    api_key = st.secrets["GEMINI_API_KEY"]
    model = st.secrets["GEMINI_MODEL"]

    url = (
        "https://generativelanguage.googleapis.com"
        f"/v1beta/models/{model}:generateContent"
    )

    prompt = f"""
    You are a professional computer science teacher
    for the YouTube channel Apni Pathashala.

    Create an educational YouTube Shorts script.

    Topic: {topic}

    Rules:

    1. Use easy Hindi and English.
    2. Write Hindi in Devanagari.
    3. Keep technical terms in English.
    4. Target 30 to 60 seconds.
    5. Write 70 to 85 words.
    6. Start with an interesting hook.
    7. Explain using a practical example.
    8. Use accurate educational information.
    9. End with a short quiz question.
    10. Write exactly five lines,
        one spoken line per scene.

    Return only the spoken script.

    Do not include headings, timestamps,
    scene numbers or markdown.
    """

    headers = {
        "x-goog-api-key": api_key
    }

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

        max_retries = 3

    for attempt in range(max_retries + 1):

        response = requests.post(
            url,
            headers=headers,
            json=data,
            timeout=75
        )

        if response.status_code == 200:
            break

        if response.status_code in [500, 502, 503, 504]:

            if attempt < max_retries:

                wait_time = 2 ** (attempt + 1)

                st.warning(
                    f"Gemini Server Busy. "
                    f"Retrying in {wait_time} seconds... "
                    f"({attempt + 1}/{max_retries})"
                )

                time.sleep(wait_time)
                continue

        response.raise_for_status()

    result = response.json()

    candidates = result.get("candidates", [])

    if not candidates:
        return ""

    if candidates[0].get("finishReason") != "STOP":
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


# Dashboard

def dashboard():

    create_table()

    st.title("🎓 Apni Pathashala")

    st.caption("YouTube Shorts Automation")

    st.divider()

    rows = db("""
        SELECT id, topic, status
        FROM ap_shorts
        ORDER BY id DESC
    """)

    total_scripts = len(rows)

    total_videos = sum(
        row[2] == "VIDEO_READY"
        for row in rows
    )

    uploaded = sum(
        row[2] == "UPLOADED"
        for row in rows
    )

    pending = sum(
        row[2] == "SCRIPT_READY"
        for row in rows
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

    tab1, tab2 = st.tabs([
        "➕ Create Short",
        "📚 Script Library"
    ])

    # Create Script

    with tab1:

        st.subheader("Generate New Script")

        with st.form("script_form"):

            topic = st.text_input(
                "Enter Topic",
                placeholder="What is RAM?",
                max_chars=200
            )

            generate = st.form_submit_button(
                "🚀 Generate Script",
                type="primary"
            )

        if generate:

            topic = topic.strip()

            if not topic:

                st.warning(
                    "Please enter a topic."
                )

            else:

                with st.spinner(
                    "Generating Script..."
                ):

                    script = generate_script(topic)

                if script:

                    db("""
                        INSERT INTO ap_shorts
                        (topic, script)
                        VALUES (%s, %s)
                    """, (topic, script))

                    st.session_state[
                        "generated_script"
                    ] = script

                    st.rerun()

                else:

                    st.error(
                        "Script generation failed."
                    )

        if "generated_script" in st.session_state:

            st.success(
                "Script Generated and Saved!"
            )

            st.write(
                st.session_state["generated_script"]
            )

    # Script Library

    with tab2:

        st.subheader("Saved Scripts")

        if not rows:

            st.info("No scripts available.")

        else:

            titles = {
                row[0]: f"#{row[0]} - {row[1]}"
                for row in rows
            }

            selected = st.selectbox(
                "Select Script",
                list(titles),
                format_func=titles.get
            )

            result = db("""
                SELECT script
                FROM ap_shorts
                WHERE id = %s
            """, (selected,))

            saved_script = result[0][0]

            edited_script = st.text_area(
                "Edit Script",
                value=saved_script,
                height=300,
                key=f"script_{selected}"
            )

            st.caption(
                f"Words: {len(edited_script.split())}"
            )

            if st.button(
                "💾 Save Changes",
                disabled=not edited_script.strip()
            ):

                db("""
                    UPDATE ap_shorts
                    SET script = %s
                    WHERE id = %s
                """, (
                    edited_script.strip(),
                    selected
                ))

                st.session_state.pop(
                    "generated_script", None
                )

                st.success(
                    "Script Updated Successfully!"
                )

            st.download_button(
                "⬇️ Download Script",
                data=edited_script,
                file_name=f"script_{selected}.txt",
                mime="text/plain"
            )


# Application Start

try:

    dashboard()

except (KeyError, FileNotFoundError):

    st.error(
        "Please configure Streamlit Secrets."
    )

except psycopg.Error:

    st.error(
        "Database connection or query failed."
    )

except requests.HTTPError as error:

    code = error.response.status_code

    st.error(
        f"Gemini API Error {code}. "
        "Check API key, model and quota."
    )

except requests.RequestException:

    st.error(
        "Unable to connect to Gemini API."
    )
