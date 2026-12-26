import hashlib
import hmac
import io
import json
import re
import secrets
import threading
import time

from urllib.parse import urlsplit

import psycopg
import requests
import streamlit as st

from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload


# ==========================================
# YOUTUBE API CONFIGURATION
# ==========================================

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly"
]

SETTINGS = (
    "YT_CLIENT_ID",
    "YT_CLIENT_SECRET",
    "YT_REDIRECT_URI",
    "YT_CHANNEL_ID",
    "YT_ADMIN_KEY"
)


# ==========================================
# CHECK SETTINGS
# ==========================================

def settings_ok():

    if not all(
        st.secrets.get(k, "").strip()
        for k in SETTINGS
    ):

        return False

    url = urlsplit(
        st.secrets["YT_REDIRECT_URI"]
    )

    return bool(
        url.scheme == "https"
        and url.hostname
        and not url.query
        and not url.fragment
        and re.fullmatch(
            r"UC[\w-]{22}",
            st.secrets["YT_CHANNEL_ID"],
            re.ASCII
        )
        and len(
            st.secrets["YT_ADMIN_KEY"]
        ) >= 20
    )


# ==========================================
# OAUTH TEMPORARY STORAGE
# ==========================================

@st.cache_resource
def mailbox():

    return threading.Lock(), {}


def exchange(state, operation, code=None):

    mutex, entries = mailbox()

    with mutex:

        now = time.monotonic()

        for old in list(entries):

            if entries[old][0] <= now:

                del entries[old]

        if operation == "open":

            entries[state] = (
                now + 480,
                None
            )

            return True

        if state not in entries:

            return False

        if operation == "put":

            if entries[state][1] is not None:

                return False

            entries[state] = (
                now + 120,
                code
            )

            return True

        if entries[state][1] is None:

            return None

        return entries.pop(state)[1]


# ==========================================
# GOOGLE OAUTH CALLBACK
# ==========================================

def callback():

    q = st.query_params

    if (
        "state" not in q
        or not (
            "code" in q
            or "error" in q
        )
    ):

        return

    state = q.get("state", "")

    code = q.get("code", "")

    q.clear()

    ok = exchange(
        state,
        "put",
        code or "denied"
    )

    if ok and code:

        st.success(
            "Google authorization received. "
            "Return to the previous tab "
            "and click Finish connection."
        )

    else:

        st.warning(
            "Connection incomplete. "
            "Please reconnect YouTube."
        )

    st.stop()


# ==========================================
# GOOGLE AUTHENTICATION FLOW
# ==========================================

def flow(verifier):

    client = {

        "web": {

            "client_id":
                st.secrets["YT_CLIENT_ID"],

            "client_secret":
                st.secrets["YT_CLIENT_SECRET"],

            "auth_uri":
                "https://accounts.google.com/o/oauth2/v2/auth",

            "token_uri":
                "https://oauth2.googleapis.com/token",

            "redirect_uris": [
                st.secrets["YT_REDIRECT_URI"]
            ]

        }

    }

    return Flow.from_client_config(

        client,

        scopes=SCOPES,

        code_verifier=verifier,

        redirect_uri=st.secrets[
            "YT_REDIRECT_URI"
        ]

    )


# ==========================================
# YOUTUBE SERVICE
# ==========================================

def service(credentials):

    return build(
        "youtube",
        "v3",
        credentials=credentials,
        cache_discovery=False
    )


# ==========================================
# VERIFY YOUTUBE CHANNEL
# ==========================================

def channel(api):

    response = api.channels().list(
        part="id,snippet",
        mine=True
    ).execute()

    items = response.get(
        "items", []
    )

    if (
        len(items) != 1
        or items[0]["id"]
        != st.secrets["YT_CHANNEL_ID"]
    ):

        raise ValueError(
            "Channel mismatch"
        )

    return (
        items[0]["id"],
        items[0]["snippet"]["title"]
    )


# ==========================================
# YOUTUBE CONNECTION
# ==========================================

def connection():

    s = st.session_state

    if not settings_ok():

        st.info(
            "YouTube configuration incomplete. "
            "Please check all five YouTube "
            "settings in Streamlit Secrets."
        )

        return False

    # Admin Password

    if not s.get("yt_unlocked"):

        with st.form(
            "yt_login",
            clear_on_submit=True
        ):

            password = st.text_input(
                "Upload Access Key",
                type="password"
            )

            if st.form_submit_button(
                "🔐 Unlock YouTube"
            ):

                if hmac.compare_digest(
                    password.encode(),
                    st.secrets[
                        "YT_ADMIN_KEY"
                    ].encode()
                ):

                    s.yt_unlocked = True

                    st.rerun()

                else:

                    st.error(
                        "Incorrect Access Key."
                    )

        return False

    # Already Connected

    if (
        s.get("yt_credentials")
        and s.get("yt_id")
        == st.secrets["YT_CHANNEL_ID"]
    ):

        st.success(
            "✅ Connected: " + s.yt_name
        )

        st.caption(
            "Channel ID: " + s.yt_id
        )

        if st.button(
            "Disconnect this session"
        ):

            keys = (
                "yt_credentials",
                "yt_name",
                "yt_id",
                "yt_pending",
                "yt_unlocked"
            )

            for k in keys:

                s.pop(k, None)

            st.rerun()

        return True

    # Start Connection

    if st.button(
        "🔗 Connect YouTube"
    ):

        verifier = secrets.token_urlsafe(64)

        url, state = flow(
            verifier
        ).authorization_url(
            prompt="select_account consent",
            access_type="online"
        )

        exchange(
            state,
            "open"
        )

        s.yt_pending = (
            url,
            state,
            verifier
        )

    # Google Login

    if s.get("yt_pending"):

        url, state, verifier = s.yt_pending

        st.link_button(
            "Open Google - Select Apni Pathashala",
            url
        )

        st.info(
            "Google Login complete होने के बाद "
            "इसी Tab में वापस आएँ और "
            "Finish connection दबाएँ।"
        )

        if st.button(
            "Finish connection"
        ):

            code = exchange(
                state,
                "take"
            )

            if code is None:

                st.warning(
                    "Google authorization pending."
                )

            elif (
                not code
                or code == "denied"
            ):

                s.pop(
                    "yt_pending",
                    None
                )

                st.error(
                    "Login expired or cancelled."
                )

            else:

                s.pop(
                    "yt_pending",
                    None
                )

                try:

                    f = flow(verifier)

                    f.fetch_token(
                        code=code,
                        timeout=25
                    )

                    cred = f.credentials

                    with service(cred) as api:

                        cid, name = channel(api)

                    s.yt_credentials = cred

                    s.yt_id = cid

                    s.yt_name = name

                except Exception:

                    st.error(
                        "Connection failed. "
                        "Check Redirect URI, Test User, "
                        "permissions and Channel ID."
                    )

                else:

                    st.rerun()

    return False


# ==========================================
# YOUTUBE DATABASE INITIALIZATION
# ==========================================

def init(db):

    db("""
        CREATE TABLE IF NOT EXISTS ap_youtube
        (
            short_id BIGINT PRIMARY KEY
                REFERENCES ap_shorts(id),

            fingerprint TEXT NOT NULL,

            phase TEXT NOT NULL,

            metadata JSONB,

            channel_id TEXT,

            video_id TEXT UNIQUE,

            updated_at TIMESTAMPTZ
                NOT NULL DEFAULT NOW()
        )
    """)

    db("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        ap_yt_no_duplicate

        ON ap_youtube(fingerprint)

        WHERE phase IN
        (
            'SENDING',
            'CHECK',
            'UPLOADED'
        )
    """)


# ==========================================
# GET VIDEO STATUS
# ==========================================

def state_for(db, sid):

    rows = db("""
        SELECT phase,
               fingerprint,
               video_id

        FROM ap_youtube

        WHERE short_id = %s
    """, (sid,))

    if rows:

        return rows[0]

    return ("", "", None)


# ==========================================
# REGISTER VIDEO
# ==========================================

def register(db, sid, script, fp):

    return db("""
        WITH current_script AS
        (
            SELECT id

            FROM ap_shorts

            WHERE id = %s

            AND script = %s

            AND status <> 'UPLOADED'

            FOR UPDATE
        ),

        changed AS
        (
            INSERT INTO ap_youtube
            (
                short_id,
                fingerprint,
                phase
            )

            SELECT id, %s, 'READY'

            FROM current_script

            ON CONFLICT(short_id)

            DO UPDATE SET

                fingerprint = excluded.fingerprint,

                phase = 'READY',

                metadata = NULL,

                updated_at = NOW()

            WHERE ap_youtube.phase IN
            (
                'READY',
                'REJECTED'
            )

            AND ap_youtube.fingerprint
                <> excluded.fingerprint

            RETURNING short_id
        )

        UPDATE ap_shorts

        SET status = 'VIDEO_READY'

        FROM changed

        WHERE id = changed.short_id

        RETURNING id
    """, (
        sid,
        script,
        fp
    ))


# ==========================================
# APPROVE AND REJECT STATUS
# ==========================================

def transition(db, sid, fp, old, new):

    status = (
        "VIDEO_READY"
        if new == "READY"
        else "REJECTED"
    )

    return db("""
        WITH changed AS
        (
            UPDATE ap_youtube

            SET phase = %s,
                updated_at = NOW()

            WHERE short_id = %s

            AND fingerprint = %s

            AND phase = %s

            RETURNING short_id
        )

        UPDATE ap_shorts

        SET status = %s

        FROM changed

        WHERE id = changed.short_id

        RETURNING id

    """, (
        new,
        sid,
        fp,
        old,
        status
    ))


# ==========================================
# RESERVE UPLOAD
# ==========================================

def reserve(
    db,
    sid,
    fp,
    script,
    meta,
    cid
):

    return db("""
        UPDATE ap_youtube

        SET phase = 'SENDING',

            metadata = %s::jsonb,

            channel_id = %s,

            updated_at = NOW()

        WHERE short_id = %s

        AND fingerprint = %s

        AND phase = 'READY'

        AND EXISTS
        (
            SELECT 1

            FROM ap_shorts

            WHERE id = %s

            AND script = %s

            AND status = 'VIDEO_READY'
        )

        RETURNING short_id

    """, (
        json.dumps(
            meta,
            ensure_ascii=False
        ),
        cid,
        sid,
        fp,
        sid,
        script
    ))


# ==========================================
# SAVE SUCCESSFUL UPLOAD
# ==========================================

def finish(db, sid, fp, vid):

    if not re.fullmatch(
        r"[A-Za-z0-9_-]{11}",
        vid
    ):

        raise ValueError(
            "Invalid YouTube Video ID"
        )

    ok = db("""
        WITH done AS
        (
            UPDATE ap_youtube

            SET phase = 'UPLOADED',

                video_id = %s,

                updated_at = NOW()

            WHERE short_id = %s

            AND fingerprint = %s

            AND phase IN
            (
                'SENDING',
                'CHECK'
            )

            RETURNING short_id
        )

        UPDATE ap_shorts

        SET status = 'UPLOADED'

        FROM done

        WHERE id = done.short_id

        RETURNING id

    """, (
        vid,
        sid,
        fp
    ))

    if not ok:

        raise ValueError(
            "Review record changed."
        )


# ==========================================
# DEFAULT SEO GENERATION
# ==========================================

def defaults(topic, script):

    def clean(text):

        return re.sub(
            "[<>]",
            "",
            text
        ).strip()

    topic = clean(topic)

    name = "".join(
        re.findall(
            "[a-zA-Z0-9]+",
            topic
        )
    )[:32]

    tags = list(
        dict.fromkeys([
            topic[:60],
            "Apni Pathashala",
            "Hindi",
            "Education"
        ])
    )

    return {

        "title":
            topic[:88] + " #Shorts",

        "description":
            clean(script)[:950]
            + "\n\nApni Pathashala | R R Kogata",

        "hashtags":
            ("#" + name + " " if name else "")
            + "#ApniPathashala #Shorts",

        "tags":
            ", ".join(
                t for t in tags if t
            )

    }


# ==========================================
# GEMINI SEO GENERATION
# ==========================================

def suggest(topic, script):

    model = st.secrets[
        "GEMINI_MODEL"
    ]

    prompt = (
        "Generate accurate YouTube SEO metadata "
        "for an educational YouTube Short. "

        "Use Hindi and English naturally. "

        "Return JSON with string fields: "

        "title, description, hashtags, tags. "

        "Title must be under 90 characters. "

        "Generate 2 to 4 relevant hashtags. "

        "Generate comma separated tags. "

        "Do not include markdown. "

        "Avoid misleading claims and "
        "unrelated keywords. "

        "Channel Name: Apni Pathashala. "

        "Topic: " + topic +

        "\nScript: " + script
    )

    url = (
        "https://generativelanguage.googleapis.com"
        f"/v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key":
            st.secrets["GEMINI_API_KEY"]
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
        ],

        "generationConfig": {

            "responseMimeType":
                "application/json"

        }

    }

    response = requests.post(
        url,
        headers=headers,
        json=data,
        timeout=(5, 30)
    )

    response.raise_for_status()

    item = response.json()[
        "candidates"
    ][0]

    raw = "".join(
        p.get("text", "")
        for p in item["content"]["parts"]
        if not p.get("thought")
    )

    result = json.loads(raw)

    required = (
        "title",
        "description",
        "hashtags",
        "tags"
    )

    if not all(
        isinstance(
            result.get(k),
            str
        )
        for k in required
    ):

        raise ValueError(
            "Invalid SEO response."
        )

    return result


# ==========================================
# METADATA VALIDATION
# ==========================================

def metadata(
    title,
    desc,
    hashes,
    tags,
    kids,
    synthetic
):

    title = title.strip()

    desc = (
        desc.strip()
        + "\n\n"
        + hashes.strip()
    ).strip()

    tags = list(
        dict.fromkeys(
            t.strip()
            for t in tags.split(",")
            if t.strip()
        )
    )

    if (
        not title
        or len(title) > 100
        or len(desc.encode()) > 5000
        or re.search(
            r"[<>]",
            title + desc
        )
    ):

        raise ValueError(
            "Check Title and Description length."
        )

    tag_length = (
        len(",".join(tags))
        + 2 * sum(
            " " in t
            for t in tags
        )
    )

    if tag_length > 500:

        raise ValueError(
            "Please reduce tags."
        )

    if kids is None or synthetic is None:

        raise ValueError(
            "Please select Audience and "
            "Synthetic Content options."
        )

    return {

        "snippet": {

            "title": title,

            "description": desc,

            "tags": tags,

            "categoryId": "27"

        },

        "status": {

            "privacyStatus": "private",

            "selfDeclaredMadeForKids": kids,

            "containsSyntheticMedia": synthetic

        }

    }


# ==========================================
# YOUTUBE VIDEO UPLOAD
# ==========================================

def send(api, movie, meta):

    if (
        meta["status"]["privacyStatus"]
        != "private"
    ):

        raise ValueError(
            "Private uploads only."
        )

    media = MediaIoBaseUpload(

        io.BytesIO(movie),

        mimetype="video/mp4",

        resumable=True,

        chunksize=4 * 1024 * 1024

    )

    request = api.videos().insert(

        part="snippet,status",

        body=meta,

        media_body=media,

        notifySubscribers=False

    )

    result = None

    while result is None:

        progress, result = request.next_chunk(
            num_retries=2
        )

    return result["id"]


# ==========================================
# SECURE UPLOAD WITH APPROVAL
# ==========================================

def upload(
    db,
    sid,
    fp,
    script,
    movie,
    meta,
    approved
):

    s = st.session_state

    if (
        not approved
        or not s.get("yt_unlocked")
        or not s.get("yt_credentials")
        or s.get("yt_id")
        != st.secrets["YT_CHANNEL_ID"]
        or hashlib.sha256(
            movie
        ).hexdigest() != fp
    ):

        st.error(
            "Approval or channel missing. "
            "Please review the video again."
        )

        return

    try:

        api = service(
            s.yt_credentials
        )

        cid, name = channel(api)

    except Exception:

        st.error(
            "Channel verification failed. "
            "Please reconnect YouTube."
        )

        return

    with api:

        if not reserve(
            db,
            sid,
            fp,
            script,
            meta,
            cid
        ):

            st.warning(
                "Script or review changed. "
                "Please check again."
            )

            return

        try:

            vid = send(
                api,
                movie,
                meta
            )

        except Exception:

            db("""
                UPDATE ap_youtube

                SET phase = 'CHECK'

                WHERE short_id = %s

                AND phase = 'SENDING'
            """, (sid,))

            st.warning(
                "Upload unconfirmed. "
                "Check YouTube Studio "
                "before retrying."
            )

            return

    s.last_yt_link = (
        "https://youtu.be/" + vid
    )

    st.link_button(
        "Open Uploaded Video",
        s.last_yt_link
    )

    finish(
        db,
        sid,
        fp,
        vid
    )

    st.success(
        "✅ Private Upload Accepted. "
        "YouTube processing may still be running."
    )


# ==========================================
# UPLOAD HISTORY
# ==========================================

def history(db, connected):

    rows = db("""
        SELECT
            y.short_id,
            s.topic,
            y.phase,
            y.video_id,
            y.fingerprint,
            y.updated_at <
                NOW() - INTERVAL '20 minutes',
            y.channel_id

        FROM ap_youtube y

        JOIN ap_shorts s
        ON s.id = y.short_id

        ORDER BY y.updated_at DESC

        LIMIT 50
    """)

    if not rows:

        st.info(
            "No video history available."
        )

        return

    for (
        sid,
        topic,
        phase,
        vid,
        fp,
        stale,
        cid
    ) in rows:

        st.divider()

        st.text(
            f"#{sid} | {topic} | {phase}"
        )

        if vid:

            st.link_button(
                f"Open Video #{sid}",
                "https://youtu.be/" + vid
            )

        elif phase in (
            "CHECK",
            "SENDING"
        ):

            st.warning(
                "Check YouTube Studio "
                "before uploading again."
            )

            if (
                connected
                and cid == st.session_state.yt_id
                and (
                    phase == "CHECK"
                    or stale
                )
            ):

                existing = st.text_input(
                    "Existing YouTube Video ID",
                    key=f"id_{sid}"
                ).strip()

                if existing and st.button(
                    "Verify and Save Existing ID",
                    key=f"recover_{sid}"
                ):

                    try:

                        with service(
                            st.session_state.yt_credentials
                        ) as api:

                            response = api.videos().list(
                                part="snippet,status",
                                id=existing
                            ).execute()

                            item = response["items"][0]

                        if (
                            item["snippet"]["channelId"]
                            != cid
                            or item["status"]["privacyStatus"]
                            != "private"
                        ):

                            raise ValueError(
                                "Invalid video."
                            )

                        finish(
                            db,
                            sid,
                            fp,
                            existing
                        )

                    except Exception:

                        st.error(
                            "Private video ID "
                            "could not be confirmed."
                        )

                    else:

                        st.rerun()

                if not existing and st.checkbox(
                    "I have verified that "
                    "the upload did not happen.",
                    key=f"absent_{sid}"
                ):

                    if st.button(
                        "Return to Review",
                        key=f"retry_{sid}"
                    ):

                        db("""
                            UPDATE ap_youtube

                            SET phase = 'READY'

                            WHERE short_id = %s

                            AND phase = %s
                        """, (
                            sid,
                            phase
                        ))

                        st.rerun()


# ==========================================
# VIDEO REVIEW
# ==========================================

def review(db):

    s = st.session_state

    movie = s.get("movie")

    sid = s.get("audio_id")

    src = s.get("movie_source")

    if (
        not movie
        or not sid
        or not src
        or src[:2] != (
            s.get("audio_script"),
            s.get("audio_data")
        )
    ):

        st.info(
            "Please generate audio and video first."
        )

        return

    fp = hashlib.sha256(
        movie
    ).hexdigest()

    rows = db("""
        SELECT topic, script, status

        FROM ap_shorts

        WHERE id = %s
    """, (sid,))

    if (
        not rows
        or rows[0][1] != s.audio_script
    ):

        st.warning(
            "Script has changed. "
            "Please generate new audio and video."
        )

        return

    topic, script, status = rows[0]

    phase, stored, vid = state_for(
        db,
        sid
    )

    if vid:

        st.link_button(
            "Already Uploaded - View Video",
            "https://youtu.be/" + vid
        )

        return

    if (
        stored != fp
        or phase in ("SENDING", "CHECK")
        or status == "UPLOADED"
    ):

        st.warning(
            "Review locked. "
            "Check Upload History."
        )

        return

    st.subheader(
        f"#{sid} - {topic}"
    )

    # Video Preview

    st.video(movie)

    # Rejected Video

    if phase == "REJECTED":

        st.warning(
            "Video Rejected. "
            "Not uploaded to YouTube."
        )

        if st.button(
            "Reopen Review"
        ):

            transition(
                db,
                sid,
                fp,
                "REJECTED",
                "READY"
            )

            st.rerun()

        return

    # Reject Button

    if st.button(
        "❌ Reject Video"
    ):

        transition(
            db,
            sid,
            fp,
            "READY",
            "REJECTED"
        )

        st.rerun()

    st.divider()

    st.subheader(
        "📝 YouTube SEO"
    )

    prefix = f"yt_{sid}_{fp}_"

    fields = defaults(
        topic,
        script
    )

    # Generate SEO

    if st.button(
        "✨ Generate SEO with Gemini"
    ):

        try:

            result = suggest(
                topic,
                script
            )

            for k in fields:

                s[prefix + k] = result[k]

        except Exception:

            st.warning(
                "Gemini unavailable. "
                "Please edit current suggestions."
            )

    inputs = {}

    for k in fields:

        key = prefix + k

        if key not in s:

            s[key] = fields[k]

        if k == "description":

            inputs[k] = st.text_area(
                k.title(),
                key=key,
                height=200
            )

        else:

            inputs[k] = st.text_input(
                k.title(),
                key=key
            )

    st.divider()

    # Audience Settings

    st.subheader(
        "⚙️ Upload Settings"
    )

    choices = [
        "No",
        "Yes"
    ]

    kids = st.radio(
        "Made for kids?",
        choices,
        index=None,
        horizontal=True,
        key=prefix + "kids"
    )

    altered = st.radio(
        "Realistic altered or synthetic content?",
        choices,
        index=None,
        horizontal=True,
        key=prefix + "altered"
    )

    try:

        meta = metadata(

            inputs["title"],

            inputs["description"],

            inputs["hashtags"],

            inputs["tags"],

            None
            if kids is None
            else kids == "Yes",

            None
            if altered is None
            else altered == "Yes"

        )

    except ValueError as exc:

        st.info(str(exc))

        return

    if (
        not s.get("yt_credentials")
        or not s.get("yt_unlocked")
    ):

        st.info(
            "Connect YouTube first."
        )

        return

    st.divider()

    st.subheader(
        "✅ Final Approval"
    )

    st.write(
        "Channel: " + s.yt_name
    )

    st.write(
        "Channel ID: " + s.yt_id
    )

    st.info(
        "Privacy: Private"
    )

    st.caption(
        "Hashtags will be included "
        "in the description."
    )

    st.markdown(
        "[YouTube Terms]"
        "(https://www.youtube.com/t/terms)"
        " | "
        "[YouTube Studio]"
        "(https://studio.youtube.com/)"
    )

    decision = hashlib.sha256(
        (
            prefix
            + json.dumps(meta)
            + s.yt_id
        ).encode()
    ).hexdigest()

    # Human Approval Required

    approve = st.checkbox(

        "मैंने वीडियो और सभी विवरण जाँच लिए हैं। "
        "इस वीडियो को Private Upload करने "
        "की अनुमति देता हूँ।",

        key="approve_" + decision

    )

    if st.button(

        "🚀 Approve & Upload Private",

        disabled=not approve,

        type="primary",

        key="send_" + decision

    ):

        with st.spinner(
            "Verifying Channel and Uploading Video..."
        ):

            upload(
                db,
                sid,
                fp,
                script,
                movie,
                meta,
                approve
            )


# ==========================================
# YOUTUBE STUDIO MAIN PAGE
# ==========================================

def page(db):

    st.title(
        "📤 YouTube Studio"
    )

    st.caption(
        "Apni Pathashala | YouTube Automation"
    )

    init(db)

    connected = connection()

    if not connected:

        return

    st.divider()

    tab1, tab2 = st.tabs([
        "🎬 Review & Upload",
        "📜 Upload History"
    ])

    with tab1:

        review(db)

    with tab2:

        history(
            db,
            connected
        )
