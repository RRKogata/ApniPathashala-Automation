"""15-day video/audio library for Apni Pathashala. No YouTube delete permission or calls."""
import hashlib
import hmac
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import psycopg

IST = ZoneInfo("Asia/Kolkata")
DDL = """
CREATE TABLE IF NOT EXISTS ap_media_v1 (
  media_id BIGSERIAL PRIMARY KEY,
  sid BIGINT NOT NULL REFERENCES ap_shorts(id),
  fingerprint TEXT NOT NULL,
  narration TEXT NOT NULL,
  audio BYTEA, movie BYTEA,
  size_bytes BIGINT NOT NULL,
  saved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  verified_at TIMESTAMPTZ,
  verified_channel TEXT, verified_video TEXT,
  deleted_at TIMESTAMPTZ,
  reason TEXT,
  UNIQUE(sid,fingerprint)
)"""

# The immutable upload ID, confirmed channel and exact rendered bytes must agree.
AUTO = """
UPDATE ap_media_v1 m SET movie=NULL,audio=NULL,deleted_at=now(),reason='AUTO'
FROM ap_youtube y, ap_shorts s
WHERE m.sid=y.short_id AND s.id=m.sid AND s.status='UPLOADED'
AND m.fingerprint=y.fingerprint AND y.phase='UPLOADED'
AND y.video_id=m.verified_video AND y.channel_id=m.verified_channel
AND y.channel_id=%s AND m.verified_at IS NOT NULL
AND m.saved_at<=now()-interval '360 hours'
AND m.deleted_at IS NULL AND m.movie IS NOT NULL
RETURNING m.media_id,m.size_bytes"""

SAVE = """
INSERT INTO ap_media_v1(sid,fingerprint,narration,audio,movie,size_bytes)
SELECT id,%s,%s,%s,%s,%s FROM ap_shorts WHERE id=%s AND script=%s
ON CONFLICT(sid,fingerprint) DO NOTHING RETURNING media_id"""

MANUAL = """
WITH removed AS (
  UPDATE ap_media_v1 m SET movie=NULL,audio=NULL,deleted_at=now(),reason='MANUAL'
  WHERE m.media_id=%s AND m.sid=%s AND m.fingerprint=%s AND m.deleted_at IS NULL
    AND NOT EXISTS (SELECT 1 FROM ap_youtube y WHERE y.short_id=m.sid
      AND y.fingerprint=m.fingerprint AND y.phase IN ('SENDING','CHECK'))
  RETURNING m.sid,m.fingerprint,m.media_id
), cleared AS (
  UPDATE ap_shorts s SET status='SCRIPT_READY' FROM removed r, ap_youtube y
  WHERE s.id=r.sid AND y.short_id=s.id AND y.fingerprint=r.fingerprint
    AND s.status='VIDEO_READY' AND y.phase='READY' RETURNING s.id
)
SELECT media_id FROM removed"""

VERIFY = """
UPDATE ap_media_v1 m SET verified_at=now(),verified_video=y.video_id,verified_channel=y.channel_id
FROM ap_youtube y WHERE m.sid=y.short_id AND m.fingerprint=y.fingerprint
AND m.deleted_at IS NULL AND m.verified_at IS NULL AND y.phase='UPLOADED'
AND y.video_id=%s AND y.channel_id=%s RETURNING m.media_id"""

LIST = """
SELECT m.media_id,m.sid,s.topic,m.fingerprint,m.saved_at,m.saved_at+interval '360 hours',
       m.size_bytes,m.verified_at,COALESCE(y.phase,'OLDER VERSION'),y.video_id,
       m.deleted_at,m.reason
FROM ap_media_v1 m JOIN ap_shorts s ON s.id=m.sid
LEFT JOIN ap_youtube y ON y.short_id=m.sid AND y.fingerprint=m.fingerprint
ORDER BY m.saved_at DESC,m.media_id DESC"""


def verify_uploads(db, api, cid):
    todo=db("""SELECT y.video_id FROM ap_youtube y JOIN ap_media_v1 m
        ON m.sid=y.short_id AND y.fingerprint=m.fingerprint
        WHERE y.channel_id=%s AND y.phase='UPLOADED' AND y.video_id IS NOT NULL
        AND m.deleted_at IS NULL AND m.verified_at IS NULL""",(cid,))
    ids=[r[0] for r in todo]
    count=0
    for i in range(0,len(ids),50):
        batch=ids[i:i+50]
        result=api.videos().list(part="snippet,status",id=",".join(batch)).execute()
        for item in result.get("items",[]):
            status=item.get("status",{})
            if (item.get("id") in batch and item.get("snippet",{}).get("channelId")==cid
                and status.get("privacyStatus")=="private"
                and status.get("uploadStatus")=="processed"):
                count+=len(db(VERIFY,(item["id"],cid)))
    return count


def erase_session(s):
    for key in ("movie","movie_source","registered_clip","audio_id","audio_data",
                "audio_script","speech_track","motion_report","cue_preview","saved_media","restore_clip"):
        s.pop(key,None)


def capture(db):
    import streamlit as st
    s=st.session_state
    sid,script,audio,movie=(s.get(k) for k in ("audio_id","audio_script","audio_data","movie"))
    source=s.get("movie_source")
    if not (sid and script and audio and movie and source and source[:2]==(script,audio)):
        return
    fp=hashlib.sha256(movie).hexdigest()
    if s.get("saved_media")== (sid,fp):
        return
    try:
        added=db(SAVE,(fp,script,audio,movie,len(movie)+len(audio),sid,script))
        if not added:
            current=db("SELECT deleted_at FROM ap_media_v1 WHERE sid=%s AND fingerprint=%s",(sid,fp))
            if not current or current[0][0] is not None:
                st.warning("यह कॉपी सेव नहीं हुई। पुरानी कॉपी हट चुकी है या script बदली है। MP4 डाउनलोड करें।")
                return
        s.saved_media=(sid,fp)
        if added:
            st.success("MP4 और MP3 Media Library में सेव हो गए।")
    except psycopg.Error:
        st.warning("Media सेव नहीं हुआ। MP4 डाउनलोड करें और Neon में खाली जगह जाँचें।")


def check(db,force=False):
    import streamlit as st
    import youtube_studio as yt
    s=st.session_state
    cid=st.secrets.get("YT_CHANNEL_ID","")
    if not (s.get("yt_credentials") and s.get("yt_unlocked") and cid and s.get("yt_id")==cid):
        if force:
            st.info("YouTube Studio में अपने चैनल से Connect करें।")
        return
    if not force and time.time()-s.get("media_check",0)<60:
        return
    s.media_check=time.time()
    try:
        with yt.service(s.yt_credentials) as api:
            n=verify_uploads(db,api,cid)
        if force or n:
            st.info(f"{n} नई Private uploads की processing की पुष्टि हुई।")
    except Exception:
        st.warning("YouTube जाँच पूरी नहीं हुई। जिनकी पुष्टि नहीं हुई, वे सुरक्षित हैं।")


def maintain(db):
    import streamlit as st
    s=st.session_state
    db(DDL)
    check(db)
    cid=st.secrets.get("YT_CHANNEL_ID","")
    if cid:
        db(AUTO,(cid,))
    if s.get("saved_media"):
        deleted=db("SELECT deleted_at FROM ap_media_v1 WHERE sid=%s AND fingerprint=%s",s.saved_media)
        if deleted and deleted[0][0]:
            erase_session(s)
    reminder=db("""SELECT count(*) FILTER (WHERE deleted_at IS NULL
                  AND saved_at<=now()-interval '336 hours'),
                  count(*) FILTER (WHERE reason='AUTO' AND deleted_at>now()-interval '7 days')
                  FROM ap_media_v1""")[0]
    if reminder[0]:
        st.sidebar.warning(f"🔔 {reminder[0]} वीडियो 14 दिन या उससे पुराने हैं। Media Library देखें।")
    if reminder[1]:
        st.sidebar.info(f"पिछले 7 दिन में {reminder[1]} कॉपी Auto-delete हुईं।")


def local(t):
    return t.astimezone(IST).strftime("%d %b %Y, %I:%M %p")


def delete(db,row,password,word,secret):
    mid,sid,_,fp=row[:4]
    if not isinstance(secret,str) or len(secret)<20 or not hmac.compare_digest(
            password.encode(),secret.encode()) or word.strip()!=f"DELETE {mid}":
        return False
    return bool(db(MANUAL,(mid,sid,fp)))


def library(db,upload_page):
    import streamlit as st
    s=st.session_state
    st.title("Media Library")
    st.caption("समय IST में है। 15 दिन फ़ाइल सेव होने से गिने जाते हैं।")
    if s.pop("removed_success",False):
        st.success("चुनी हुई MP4 और MP3 की ऐप कॉपी हटा दी गई।")
    if st.button("Verify Private Uploads"):
        check(db,True)
        cid=st.secrets.get("YT_CHANNEL_ID","")
        if cid:
            db(AUTO,(cid,))
    rows=db(LIST)
    active=[r for r in rows if not r[10]]
    gone=[r for r in rows if r[10]]
    now=datetime.now(IST)
    due=[r for r in active if (r[5]-now).total_seconds()<=86400]
    a,b,c=st.columns(3)
    a.metric("Saved videos",len(active))
    b.metric("Audio + video",f"{sum(r[6] for r in active)/1048576:.1f} MB")
    c.metric("Reminders",len(due))
    for r in due:
        name=f"#{r[0]} • {r[2]} • {local(r[5])}"
        if r[7] and r[8]=="UPLOADED" and r[9]:
            st.warning(f"🔔 {name} • इस समय के बाद Auto-delete की पात्रता।")
        else:
            st.info(f"🔔 {name} • 15 दिन की तारीख। Private upload सत्यापित नहीं है। Auto-delete बंद है।")
    one,two=st.tabs(["My videos","Deletion report"])
    with two:
        if not gone:
            st.info("अभी किसी कॉपी को नहीं हटाया गया।")
        else:
            st.table([{"ID":r[0],"Topic":r[2],"Deleted (IST)":local(r[10]),"Mode":r[11],
                       "MB":round(r[6]/1048576,2),"YouTube ID":r[9] or "—"} for r in gone])
    with one:
        if not active:
            st.info("इस अपडेट के बाद बनने वाले Shorts यहाँ दिखेंगे।")
            return
        by_id={r[0]:r for r in active}
        mid=st.selectbox("Video",list(by_id),format_func=lambda i:f"#{i} • {by_id[i][2]}")
        row=by_id[mid]
        _,sid,topic,fp,saved,expiry,size,verified,phase,vid,_,_=row
        st.text(f"Saved: {local(saved)} IST   •   15 days: {local(expiry)} IST")
        st.caption(f"{phase} • {size/1048576:.2f} MB")
        if verified:
            st.success("Private + processed verified • "+local(verified))
        else:
            st.info("सत्यापन बाकी है। यह कॉपी अपने आप नहीं हटेगी।")
        if vid:
            st.link_button("View on YouTube","https://youtu.be/"+vid)
        if st.toggle("Preview / Download",key=f"load_{mid}"):
            item=db("""SELECT narration,audio,movie FROM ap_media_v1
                       WHERE media_id=%s AND deleted_at IS NULL""",(mid,))
            if item:
                script,audio,movie=item[0]
                audio,movie=bytes(audio),bytes(movie)
                st.video(movie)
                st.download_button("Download MP4",movie,f"short_{mid}.mp4","video/mp4")
                st.download_button("Download MP3",audio,f"voice_{mid}.mp3","audio/mpeg")
                if phase in ("READY","REJECTED") and st.button("Load for YouTube review"):
                    current=db("SELECT script FROM ap_shorts WHERE id=%s",(sid,))
                    if current and current[0][0]==script:
                        erase_session(s)
                        s.audio_id,s.audio_script,s.audio_data=sid,script,audio
                        s.movie,s.movie_source=movie,(script,audio,topic,"Auto",False)
                        s.saved_media=s.registered_clip=(sid,fp)
                        s.motion_report="Restored from Media Library"
                        st.success("वीडियो तैयार है। Upload के लिए अलग से approval देना होगा।")
                        st.page_link(upload_page,label="Open YouTube Studio")
                    else:
                        st.warning("Script बदल चुकी है। नया वीडियो बनाएँ।")
        if phase in ("CHECK","SENDING"):
            st.warning("Upload की जाँच पूरी होने तक Delete बंद है।")
            return
        with st.expander("🗑 Delete app copy"):
            st.warning("MP3 और MP4 की यह ऐप कॉपी स्थायी रूप से हटेगी। YouTube और script सुरक्षित रहेंगे।")
            if not verified:
                st.warning("सफल Private Upload की पुष्टि नहीं हुई है। पहले अपनी कॉपी डाउनलोड करें।")
            with st.form(f"remove_{mid}",clear_on_submit=True):
                word=st.text_input(f"पुष्टि के लिए DELETE {mid} लिखें")
                key=st.text_input("YT_ADMIN_KEY",type="password")
                if st.form_submit_button("Delete app copy",type="primary"):
                    if delete(db,row,key,word,st.secrets.get("YT_ADMIN_KEY","")):
                        if s.get("saved_media")== (sid,fp):
                            erase_session(s)
                        s.removed_success=True
                        st.rerun()
                    else:
                        st.error("Delete नहीं हुआ। Admin key, पुष्टि और upload status जाँचें।")


if __name__=="__main__":
    # Non-interactive scheduled cleanup. No Google credentials are read.
    with psycopg.connect(os.environ["DATABASE_URL"],connect_timeout=20) as conn:
        result=conn.execute(AUTO,(os.environ["YT_CHANNEL_ID"],)).fetchall()
    print("Expired verified copies removed:",len(result))


def mount(db,pages,youtube_page):
    import streamlit as st
    def media_screen():
        library(db,youtube_page)
    pages.append(st.Page(media_screen,title="Media Library",icon="🗂️",url_path="MediaLibrary"))
    maintain(db)
    selected=st.navigation(pages)
    selected.run()
    capture(db)
    if selected.url_path=="YouTube" and st.session_state.get("yt_credentials"):
        @st.fragment(run_every="90s")
        def refresh_verification():
            check(db)
        refresh_verification()
