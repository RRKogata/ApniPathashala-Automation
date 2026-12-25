"""Apni Pathashala — Streamlit video page. Requires FFmpeg, libass and Noto."""
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

import streamlit as st


def run(args, root, timeout=45):
    return subprocess.run(args, cwd=root, timeout=timeout, check=True,
                          capture_output=True, text=True, errors="replace")


def timeline(script, duration, silence, track):
    """Map speech events to printed words. Abbreviations may span several events."""
    words = script.split()
    lines = [line.split() for line in script.splitlines() if line.strip()]
    if not words or len(words) > 450:
        raise ValueError("Use a script containing 1–450 words.")
    starts = []
    for line in lines:
        starts.append(sum(map(len, lines[:len(starts)])))
    spans = []
    if track:
        spoken, marks = track
        norm = lambda x: re.sub(r"[^a-z0-9\u0900-\u0963\u0966-\u097f]", "", x.lower())
        events = [(t, d, norm(w)) for t, d, w in marks if norm(w)]
        j = 0
        for w in spoken:
            target = norm(w)
            if j >= len(events) or not target:
                break
            begin = events[j][0]
            token = ""
            while j < len(events) and len(token) < len(target):
                token += events[j][2]
                j += 1
            if token != target:
                break
            spans.append((begin, min(duration, sum(events[j-1][:2]))))
        if (len(spans) == len(words) and j == len(events)
                and all(0 <= a < b <= duration for a,b in spans)
                and all(x[0] < y[0] for x,y in zip(spans,spans[1:]))):
            return words, starts, spans, "Voice word timestamps"
    # Use pauses to delimit sentences when the engine did not return exact events.
    cuts = [(a,b) for a,b in silence if a > .1 and b < duration-.12]
    end = next((a for a,b in silence if b >= duration-.12 and a > .1), duration)
    if len(cuts) >= len(lines)-1:
        cuts = sorted(sorted(cuts, key=lambda ab: ab[0]-ab[1])[:len(lines)-1])
        windows = list(zip([0]+[b for a,b in cuts], [a for a,b in cuts]+[end]))
        label = "Estimated words • sentence pauses" if cuts else "Estimated word timing"
    else:
        lines, windows, label = [words], [(0, end)], "Estimated word timing"
    spans = []
    for line,(a,b) in zip(lines,windows):
        weights = [max(2,len(w))**.67 for w in line]
        scale = (b-a)/sum(weights)
        for w in weights:
            spans.append((a,a+w*scale))
            a += w*scale
    return words, starts, spans, label


def stamp(t):
    n = round(max(0,t)*100)
    return f"{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}"


def safe(text):
    return text.translate(str.maketrans({"\\":" ", "{":"(", "}":")"}))


def color(rgb):
    return "\\1c&H"+rgb[4:6]+rgb[2:4]+rgb[:2]+"&"


WHITE, MINT, GOLD, SKY = "F6F9FF", "50E8D3", "FFD273", "85B9FF"
INK, PANEL, LINE = "0B162D", "122744", "2E5072"
HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Noto Sans,80,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,110,170,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""


def design(script, topic, duration, timing, template="Auto"):
    words, starts, spans, mode = timing
    events = [HEADER]
    total = int(duration*1000)

    def event(a,b,style,content,z=2):
        if b-a >= .01:
            events.append(f"Dialogue: {z},{stamp(a)},{stamp(b)},Default,,0,0,0,,"
                          f"{{{style}}}{content}\n")

    def label(a,b,x,y,size,text,c=WHITE,fx="",z=3):
        pos = "" if "\\move" in fx else f"\\pos({x},{y})"
        event(a,b,pos+f"\\fs{size}"+color(c)+fx,text,z)

    def path(a,b,x,y,c,shape,fx="",z=1):
        pos = "" if "\\move" in fx else f"\\pos({x},{y})"
        event(a,b,"\\an7"+pos+color(c)+fx+"\\p1",shape,z)

    def box(a,b,x,y,w,h,c,fx="",z=1):
        path(a,b,x,y,c,f"m 0 0 l {w} 0 {w} {h} 0 {h}",fx,z)

    def dot(a,b,x,y,r,c,fx="",z=2):
        path(a,b,x-r,y-r,c,f"m {r} 0 b {2*r} 0 {2*r} {2*r} {r} {2*r} "
             f"b 0 {2*r} 0 0 {r} 0",fx,z)

    def move(x,y,u,v,ms):
        return f"\\move({x},{y},{u},{v},0,{ms})"

    # Animated backdrop and original mortarboard mark
    box(0,duration,76,458,862,535,PANEL,z=0)
    for j in range(16):
        x = 120 + (j*193)%780
        y = 505 + (j*83)%444
        dot(0,duration,x,y,3,LINE,move(x,y,x+20,y-34,total),1)
    path(0,duration,100,196,MINT,"m 0 22 l 55 0 110 22 55 44",move(65,196,100,196,400)+r"\fad(180,0)")
    path(0,duration,119,232,SKY,"m 0 0 l 36 15 72 0 72 20 36 37 0 20",r"\fad(350,0)")
    box(0,duration,202,219,5,40,GOLD,r"\fad(420,0)")
    label(0,duration,472,233,50,"APNI PATHASHALA",WHITE,r"\fad(300,0)")
    label(0,duration,505,360,62 if len(topic)<23 else 47,safe(topic[:55]),MINT,r"\fad(200,0)")
    box(0,duration,95,1373,810,7,LINE)
    box(0,duration,95,1373,810,7,MINT,
        move(-715,1373,95,1373,total)+r"\clip(95,1373,905,1380)",2)
    label(0,duration,233,1450,39,"R R Kogata",SKY)
    label(max(.1,duration-4),duration,722,1450,38,"SUBSCRIBE",GOLD,
          move(722,1485,722,1450,350)+r"\fad(250,100)")

    key = (topic+" "+script).lower()
    if template == "Auto":
        template = next((name for pattern,name in [
            (r"\b(python|javascript|print|coding|java|programming)\b","Code"),
            (r"\b(ram|storage|memory|byte)\b","Memory"),
            (r"\b(ai|artificial intelligence|neural|machine learning)\b","AI"),
            (r"\b(network|networking|router|internet|packet)\b","Network"),
            (r"\b(solar system|planet|orbit|earth)\b|ग्रह|सौर मंडल","Orbit")
        ] if re.search(pattern,key)), "Lesson")

    def diagram(a,b,k,phrase):
        fade = r"\fad(160,130)"
        label(a,b,500,520,33,f"{k+1:02}   /   {len(starts):02}",SKY,fade)
        if k == len(starts)-1 and ("?" in phrase or "？" in phrase):
            label(a,b,500,730,236,"?",GOLD,r"\fscx60\fscy60\t(0,320,\fscx100\fscy100)\fad(160,130)")
            label(a,b,500,911,42,"YOUR TURN",MINT,fade)
            return
        if template == "AI" and re.search("face unlock|face recognition",phrase.lower()):
            box(a,b,409,580,182,250,SKY,fade)
            box(a,b,416,587,168,236,INK,fade)
            dot(a,b,500,662,34,MINT,fade)
            box(a,b,450,711,100,47,MINT,fade)
            box(a,b,401,600,198,6,GOLD,move(401,600,401,801,int((b-a)*850))+fade,3)
            label(a,b,500,905,45,"Face unlock",WHITE,fade)
        elif template in ("AI","Network"):
            nodes = [[(231,642),(231,785)],[(500,595),(500,715),(500,835)],[(769,715)]]
            if template=="Network":
                nodes = [[(231,715)],[(500,715)],[(769,715)]]
            for left,right in zip(nodes,nodes[1:]):
                for x,y in left:
                    for u,v in right:
                        path(a,b,0,0,LINE,f"m {x} {y} l {u} {v} {u} {v+5} {x} {y+5}",fade)
            for group in nodes:
                for x,y in group:
                    dot(a,b,x,y,29,SKY,fade)
                    dot(a,b,x,y,17,INK,fade)
            for j in range(min(8, max(1,int((b-a)/1.2)))):
                t = a+j*1.2
                route = [group[j%len(group)] for group in nodes]
                for step,((x,y),(u,v)) in enumerate(zip(route,route[1:])):
                    s = t+step*.55
                    dot(s,min(s+.58,b),x,y,12,GOLD,move(x-12,y-12,u-12,v-12,550),4)
            names = ["Input","Model","Output"] if template=="AI" else ["Device","Router","Server"]
            for x,name in zip([231,500,769],names):
                label(a,b,x,906,39,name,MINT,fade)
        elif template=="Code":
            code, lang = ('print("Hello")',"Python")
            if "javascript" in key:
                code, lang = ('console.log("Hello");',"JavaScript")
            elif re.search(r"\bjava\b", key):
                code, lang = ('System.out.println("Hello");',"Java")
            label(a,b,500,612,42,lang,SKY,fade)
            length = min(2,(b-a)*.58)
            for j in range(len(code)):
                label(a+j*length/len(code),a+(j+1)*length/len(code),500,718,
                      40 if len(code)>22 else 52,code[:j+1]+"|",MINT)
            label(a+length,b,500,718,40 if len(code)>22 else 52,code,MINT)
            label(a+length,b,500,851,52,"Hello",GOLD,fade)
        elif template=="Memory":
            for j in range(8):
                x = 156+j*88
                box(a,b,x,666,75,104,LINE,fade)
                box(a+(b-a)*.075*j,b,x,666,75,104,MINT,fade,2)
                label(a,b,x+37,805,32,str(j),WHITE,fade)
            label(a,b,500,910,43,"Memory addresses",SKY,fade)
        elif template=="Orbit":
            dot(a,b,500,714,69,GOLD,fade)
            for j in range(60):
                angle=2*math.pi*j/60
                dot(a,b,round(500+265*math.cos(angle)),round(714+116*math.sin(angle)),2,LINE)
                dot(a+(b-a)*j/60,a+(b-a)*(j+1)/60,round(500+265*math.cos(angle)),
                    round(714+116*math.sin(angle)),21,MINT)
            label(a,b,500,920,41,"Orbit",WHITE,fade)
        else:
            main = " ".join(phrase.split()[:5])
            label(a,b,500,716,69 if len(main)<25 else 49,safe(main),GOLD,
                  move(500,753,500,716,300)+fade)
            box(a,b,405,876,190,7,MINT,fade)
    for k,i in enumerate(starts):
        n = starts[k+1] if k+1 < len(starts) else len(words)
        a = max(0,spans[i][0]-.12) if k else 0
        b = spans[n][0]-.12 if n<len(words) else duration
        diagram(a,b,k," ".join(words[i:n]))
        j = i
        while j < n:
            q = j+1
            while q<n and q-j<5 and len(" ".join(words[j:q+1]))<=31:
                q += 1
            group = words[j:q]
            size = min(82, max(35, 1220//max(map(len,group))))
            for h in range(j,q):
                start = spans[h][0]
                end = min(spans[h][1], spans[h+1][0] if h+1 < len(words) else duration)
                stop = spans[h+1][0] if h+1 < n else b
                tokens = [safe(w) if j+m!=h else "{"+color(GOLD)+"}"+safe(w)+"{"+color(WHITE)+"}"
                          for m,w in enumerate(group)]
                label(start,end,505,1180,size," ".join(tokens))
                if stop-end>.01:
                    label(end,stop,505,1180,size,safe(" ".join(group)))
            j=q
    return "".join(events),template


def render(script,audio,topic,track=None,template="Auto"):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"voice.mp3").write_bytes(audio)
        info = run(["ffmpeg","-hide_banner","-nostdin","-i","voice.mp3","-af",
                    "silencedetect=n=-38dB:d=0.32,volumedetect","-f","null","-"],root)
        if "max_volume: -91" in info.stderr or "max_volume: -inf" in info.stderr:
            raise ValueError("Audio is silent. Generate it again.")
        duration = float(run(["ffprobe","-v","error","-show_entries","format=duration",
                              "-of","csv=p=0","voice.mp3"],root).stdout)
        if not 0 < duration <= 180:
            raise ValueError("Short duration must be 1–180 seconds.")
        pauses = [float(t) for t in re.findall(r"silence_(?:start|end): ([0-9.]+)",info.stderr)]
        timing = timeline(script,duration,list(zip(pauses[::2],pauses[1::2])),track)
        ass,kind = design(script,topic,duration,timing,template)
        (root/"lesson.ass").write_text(ass,encoding="utf-8")
        run(["ffmpeg","-nostdin","-v","error","-filter_threads","1","-f","lavfi",
             "-i",f"color=c=0x{INK}:s=1080x1920:r=30:d={duration}","-i","voice.mp3",
             "-vf","ass=lesson.ass","-c:v","libx264","-threads","2","-preset","ultrafast",
             "-crf","20","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","44100",
             "-ac","2","-movflags","+faststart","-shortest","short.mp4"],root,420)
        check = json.loads(run(["ffprobe","-v","error","-show_entries","stream=codec_type,duration",
                                "-of","json","short.mp4"],root).stdout)
        streams = {s["codec_type"]:float(s["duration"]) for s in check["streams"]}
        if min(streams.get("video",0),streams.get("audio",0)) < duration-.25:
            raise ValueError("Incomplete MP4. Please render again.")
        return (root/"short.mp4").read_bytes(),kind,timing[3]


def show():
    st.title("🎬 Video Studio")
    s=st.session_state
    script, audio = s.get("audio_script"), s.get("audio_data")
    if not script or not audio:
        st.info("Dashboard के Audio Studio में Generate Audio दबाएँ। फिर यहीं आएँ।")
        return
    data = s.get("speech_track")
    track = data[2:] if data and data[:2]==(script,audio) else None
    if not track or not track[1]:
        st.warning("शब्दों की टाइमिंग अनुमानित होगी। नई टाइमिंग के लिए Audio Studio में दोबारा आवाज़ बनाएँ।")
    st.audio(audio,format="audio/mpeg")
    with st.expander("Display script"):
        st.text(script)
    heading = st.text_input("Video heading",value=" ".join(script.split()[:3]).strip("।,.?"),
                            max_chars=55,key=f"heading_{s.get('audio_id')}")
    style = st.selectbox("Animation",["Auto","AI","Memory","Network","Code","Orbit","Lesson"])
    source=(script,audio,heading,style)
    if st.button("Generate Animated Short",type="primary"):
        try:
            with st.spinner("Rendering 1080 × 1920 MP4…"):
                movie,kind,mode = render(script,audio,heading,track,style)
            s.movie = movie
            s.movie_source = source
            s.motion_report = f"{kind} • {mode} • 30 FPS"
        except subprocess.CalledProcessError as e:
            st.error("FFmpeg render failed.")
            st.code((e.stderr or "")[-450:])
        except (ValueError,OSError,subprocess.TimeoutExpired) as e:
            st.error(str(e))
    if s.get("movie_source")==source and s.get("movie"):
        st.caption(s.motion_report)
        st.video(s.movie)
        st.download_button("Download MP4",s.movie,"ApniPathashala.mp4","video/mp4")


if __name__ != "pages.Video_Studio":
    show()
