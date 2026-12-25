    yt.callback()
    db("""CREATE TABLE IF NOT EXISTS ap_shorts (
        id BIGSERIAL PRIMARY KEY,
        topic TEXT NOT NULL,
        script TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'SCRIPT_READY',
        created_at TIMESTAMPTZ DEFAULT NOW()
    )""")
    yt.init(db)
    pages = [
        st.Page(dashboard, title="Dashboard", icon="🏠", default=True)
    ]
    if (Path(__file__).parent / VIDEO).is_file():
        pages.append(video_page)
    pages.append(youtube_page)
    st.navigation(pages).run()


try:
    main()
except (KeyError, FileNotFoundError):
    st.error("Streamlit Secrets में DATABASE_URL, GEMINI_API_KEY और GEMINI_MODEL जाँचें।")
except psycopg.Error:
    st.error("Neon database connection और permissions जाँचें।")
except requests.HTTPError as error:
    code = error.response.status_code
    messages = {
        400: "Check request and API key.",
        401: "Check Gemini API key.",
        403: "Check Gemini permissions.",
        404: "Check GEMINI_MODEL.",
        429: "Check quota or rate limit.",
        503: "Service unavailable after 4 attempts. Try later."
    }
    st.error(f"Gemini HTTP {code} — " + messages.get(code, "Try again later."))
except requests.Timeout:
    st.error("Gemini request timed out.")
except requests.RequestException:
    st.error("Gemini connection or response error.")
