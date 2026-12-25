    for k in fields:
        key=prefix+k
        if key not in s:
            s[key]=fields[k]
        inputs[k]=(st.text_area if k=="description" else st.text_input)(k.title(),key=key)
    choices=["No","Yes"]
    kids=st.radio("Made for kids?",choices,index=None,horizontal=True,key=prefix+"kids")
    altered=st.radio("Realistic altered or synthetic content?",choices,index=None,horizontal=True,key=prefix+"altered")
    try:
        meta=metadata(inputs["title"],inputs["description"],inputs["hashtags"],inputs["tags"],
                      None if kids is None else kids=="Yes",None if altered is None else altered=="Yes")
    except ValueError as exc:
        st.info(str(exc))
        return
    if not s.get("yt_credentials") or not s.get("yt_unlocked"):
        st.info("Connect YouTube first.")
        return
    st.text("Private • "+s.yt_name+" • "+s.yt_id)
    st.caption("Hashtags description के अंत में जाएँगे। केवल अपनी या अधिकृत सामग्री अपलोड करें।")
    st.markdown("[YouTube Terms](https://www.youtube.com/t/terms) · [YouTube Studio](https://studio.youtube.com/)")
    decision=hashlib.sha256((prefix+json.dumps(meta)+s.yt_id).encode()).hexdigest()
    approve=st.checkbox("मैंने वीडियो और विवरण जाँच लिए हैं। इस चैनल पर Private upload की अनुमति है।",
                        key="approve_"+decision)
    if st.button("Approve & Upload Private",disabled=not approve,type="primary",key="send_"+decision):
        with st.spinner("Verifying channel and uploading…"):
            upload(db,sid,fp,script,movie,meta,approve)


def page(db):
    st.title("YouTube Studio")
    init(db)
    connected=connection()
    if not connected:
        return
    one,two=st.tabs(["Review & Upload","Upload History"])
    with one:
        review(db)
    with two:
        history(db,connected)
