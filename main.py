import os, re, json, asyncio, threading, queue, sys, random, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import ttk, messagebox
import requests
import yt_dlp
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import edge_tts
from moviepy.editor import VideoFileClip, AudioFileClip, ImageClip, concatenate_videoclips, CompositeVideoClip

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
OUTPUT_DIR = APP_DIR / "output"
TEMP_DIR = APP_DIR / "temp"
OUTPUT_DIR.mkdir(exist_ok=True)
TEMP_DIR.mkdir(exist_ok=True)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "FACTEX-AI/1.0 (educational short-video creator)"})

FACTS = [
    ("space", "A day on Venus is longer than its year. Venus takes about 243 Earth days to rotate once, but about 225 Earth days to orbit the Sun.", "venus planet rotation"),
    ("ocean", "Much of the deep ocean remains unexplored. Scientists continue to discover species and ecosystems in the deep sea.", "deep ocean underwater"),
    ("animals", "Octopuses have three hearts. Two pump blood to the gills, while the third pumps it to the rest of the body.", "octopus underwater"),
    ("science", "Lightning can heat the air around it to temperatures hotter than the surface of the Sun for a brief moment.", "lightning storm"),
    ("history", "The Great Wall of China is a network of fortifications built and rebuilt by different dynasties, not one single unbroken wall.", "great wall china"),
    ("nature", "Flamingos get their pink color largely from pigments in the food they eat, including algae and tiny crustaceans.", "flamingos lake"),
    ("earth", "Earth is not a perfect sphere. Its rotation makes it bulge slightly around the equator.", "planet earth space"),
    ("animals", "Wombats produce cube-shaped droppings. The shape forms inside their intestines.", "wombat wildlife"),
    ("animals", "The axolotl can regrow lost limbs and repair parts of its spinal cord, heart and brain. Scientists study it to understand tissue regeneration.", "axolotl salamander"),
    ("animals", "The mantis shrimp has an unusually complex visual system. It detects types of light humans cannot see, including ultraviolet light.", "peacock mantis shrimp underwater"),
    ("animals", "Some jellyfish can revert to an earlier life stage instead of simply aging forward. This unusual ability earned one species the nickname immortal jellyfish, although it can still die.", "immortal jellyfish turritopsis"),
    ("animals", "The star-nosed mole has a ring of tiny, highly sensitive tentacles around its nose. It uses them to feel its way around and identify food remarkably quickly.", "star nosed mole"),
    ("animals", "The pistol shrimp snaps one claw so quickly that it creates a cavitation bubble. When the bubble collapses, it produces a powerful shock wave and a flash of light.", "pistol shrimp snapping claw"),
    ("nature", "Some fungi can infect insects and influence their behavior. The so-called zombie-ant fungus can make an infected ant climb before the fungus grows from its body.", "cordyceps zombie ant fungus"),
    ("earth", "There are lakes beneath Antarctica's ice. Some have remained isolated under thick ice for extremely long periods, making them unusual environments for scientific research.", "antarctica subglacial lake"),
    ("science", "A lightning strike can create a glassy structure in sand called a fulgurite. It forms when the intense heat fuses grains along the lightning's path.", "fulgurite lightning glass sand"),
    ("space", "On Saturn's moon Titan, rivers and lakes contain liquid methane and ethane rather than water. Its landscape has features that resemble Earth's water cycle, but with different chemicals.", "titan moon methane lakes nasa"),
    ("space", "Neutron stars are so dense that a tiny amount of their material would have an enormous mass on Earth. They are the compact remnants of certain exploded stars.", "neutron star space illustration"),
    ("history", "Ancient Roman concrete can survive in seawater for centuries. Researchers have studied how its ingredients and chemical reactions may help explain its durability.", "ancient roman concrete underwater"),
]

def get_script(topic, openai_key=""):
    if openai_key.strip():
        try:
            from openai import OpenAI
            client = OpenAI(api_key=openai_key.strip())
            prompt = ("Write an accurate, engaging 30–60 second YouTube Shorts narration about: " + topic +
                      ". Use a strong hook and 4–6 short sentences. Avoid unsupported claims. Return only narration.")
            result = client.chat.completions.create(model="gpt-4o-mini", messages=[{"role":"user","content":prompt}], temperature=0.5)
            return result.choices[0].message.content.strip()
        except Exception as exc:
            raise RuntimeError("OpenAI script generation failed: " + str(exc))
    found = next((item for item in FACTS if topic.lower() in item[0] or topic.lower() in item[2]), None)
    if found:
        return found[1]
    return (f"Here is a fascinating topic: {topic}. This subject has surprising details worth exploring. "
            "Scientists and historians study it to understand how our world works. Keep exploring, because "
            "there is always more to discover.")

def split_scenes(script):
    parts = [p.strip() for p in re.split(r'(?<=[.!?])\s+', script) if p.strip()]
    return parts[:7] or [script]

def commons_video(query):
    params = {"action":"query", "generator":"search", "gsrsearch":f"{query} filemime:video/mp4 OR filemime:video/webm OR filemime:video/ogg",
              "gsrnamespace":6, "gsrlimit":15, "prop":"imageinfo", "iiprop":"url|extmetadata", "iiurlwidth":0,
              "format":"json", "formatversion":2}
    data = SESSION.get("https://commons.wikimedia.org/w/api.php", params=params, timeout=35).json()
    pages = data.get("query", {}).get("pages", [])
    random.shuffle(pages)
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("url", "")
        if url.lower().split("?")[0].endswith((".mp4", ".webm", ".ogv", ".ogg")):
            meta = info.get("extmetadata", {})
            license_name = meta.get("LicenseShortName", {}).get("value", "License not stated")
            artist = meta.get("Artist", {}).get("value", "Creator not listed")
            page_url = "https://commons.wikimedia.org/wiki/" + page.get("title", "").replace(" ", "_")
            return {"url":url, "source":"Wikimedia Commons", "title":page.get("title", ""), "license":license_name, "creator":re.sub('<[^>]+>', '', artist), "page":page_url}
    return None

def nasa_video(query):
    search = SESSION.get("https://images-api.nasa.gov/search", params={"q":query, "media_type":"video", "page_size":20}, timeout=35).json()
    items = search.get("collection", {}).get("items", [])
    random.shuffle(items)
    for item in items:
        data = (item.get("data") or [{}])[0]
        links = item.get("links") or []
        try:
            asset_url = next((x.get("href") for x in links if x.get("rel") == "canonical"), None)
            if not asset_url: continue
            assets = SESSION.get(asset_url, timeout=35).json()
            mp4 = next((u for u in assets if isinstance(u, str) and u.lower().split("?")[0].endswith(".mp4")), None)
            if mp4:
                return {"url":mp4, "source":"NASA Image and Video Library", "title":data.get("title", query),
                        "license":"NASA media; check item-specific usage notes", "creator":data.get("photographer", "NASA"),
                        "page":data.get("nasa_id", "")}
        except Exception:
            continue
    return None

def clean_search_query(text):
    """Turn a narration sentence into a short visual-search phrase."""
    text = re.sub(r"https?://\S+", " ", text.lower())
    text = re.sub(r"[^a-z0-9\s-]", " ", text)
    stop = {"the","a","an","and","or","but","is","are","was","were","be","been","being","to","of","in","on","at","for","with","by","from","that","this","these","those","it","they","their","its","as","about","into","than","once","twice","produce","produces","produced","have","has","had","can","could","will","would","may","might","scientists","study","discover","discovered","fact","here","there"}
    words = [w for w in text.split() if w not in stop and len(w) > 1]
    return " ".join(words[:7])

def youtube_video(query):
    """Search publicly available YouTube results via yt-dlp. No API key required."""
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": False,
            "noplaylist": True, "socket_timeout": 20}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info("ytsearch8:" + query, download=False)
    entries = info.get("entries") or []
    random.shuffle(entries)
    for entry in entries:
        if not entry or not entry.get("webpage_url"):
            continue
        # Do not select livestreams or extremely short/long results for stock-style scenes.
        duration = entry.get("duration") or 0
        if entry.get("is_live") or (duration and (duration < 4 or duration > 900)):
            continue
        return {"url": entry["webpage_url"], "source": "YouTube (yt-dlp)",
                "title": entry.get("title", query), "license": "YouTube standard/platform license; reuse only with permission or a suitable license",
                "creator": entry.get("uploader", "Uploader not listed"), "page": entry["webpage_url"], "social_url": True}
    return None

def download_social_video(item, dest):
    """Download a public, accessible video URL with yt-dlp; does not bypass access controls."""
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "format": "best[ext=mp4]/best", "outtmpl": str(dest.with_suffix(".%(ext)s")),
            "merge_output_format": "mp4", "socket_timeout": 30, "retries": 2}
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([item["url"]])
    matches = list(dest.parent.glob(dest.stem + ".*"))
    matches = [p for p in matches if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
    if not matches:
        raise RuntimeError("The social video could not be downloaded. It may be private, restricted, or unsupported.")
    result = max(matches, key=lambda p: p.stat().st_size)
    if result.stat().st_size < 10000:
        result.unlink(missing_ok=True)
        raise RuntimeError("Downloaded video was unexpectedly small.")
    return result

def find_video(query):
    """Try increasingly broad, topic-aware searches across Commons, NASA and YouTube."""
    clean = clean_search_query(query)
    candidates = []
    for q in (query, clean, " ".join(clean.split()[:4]), " ".join(clean.split()[:2])):
        q = q.strip()
        if q and q.lower() not in [x.lower() for x in candidates]: candidates.append(q)
    errors = []
    # Search sources in a fallback ladder: specific phrase first, then shorter keywords.
    for q in candidates:
        for provider in (commons_video, nasa_video, youtube_video):
            try:
                result = provider(q)
                if result:
                    result["search_query"] = q
                    return result
            except Exception as exc:
                errors.append(str(exc)[:160])
    raise RuntimeError("No usable footage found for: " + query + ". Tried: " + "; ".join(candidates) +
                       ". Try a shorter species/place name, or paste a public video URL you have permission to reuse.")

def download_video(item, dest):
    if item.get("social_url"):
        return download_social_video(item, dest)
    url = item["url"]
    ext = Path(url.split("?")[0]).suffix or ".mp4"
    dest = dest.with_suffix(ext)
    with SESSION.get(url, stream=True, timeout=(20, 120)) as response:
        response.raise_for_status()
        with open(dest, "wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                if chunk: output.write(chunk)
    if dest.stat().st_size < 10000:
        dest.unlink(missing_ok=True)
        raise RuntimeError("Downloaded video was unexpectedly small.")
    return dest

async def make_voice(text, path, voice):
    await edge_tts.Communicate(text, voice).save(str(path))

def caption_image(text, size=(1080, 260)):
    img = Image.new("RGBA", size, (0,0,0,0)); draw = ImageDraw.Draw(img)
    try: font = ImageFont.truetype("arialbd.ttf", 54)
    except: font = ImageFont.load_default()
    words=text.split(); lines=[]; line=""
    for word in words:
        test=(line+" "+word).strip()
        if draw.textbbox((0,0), test, font=font)[2] < 980: line=test
        else:
            if line: lines.append(line)
            line=word
    if line: lines.append(line)
    y=15
    for line in lines[:3]:
        box=draw.textbbox((0,0), line, font=font); x=(1080-(box[2]-box[0]))//2
        draw.text((x+3,y+3),line,font=font,fill=(0,0,0,230),stroke_width=4,stroke_fill=(0,0,0,240))
        draw.text((x,y),line,font=font,fill=(255,255,255,255),stroke_width=2,stroke_fill=(10,10,10,255)); y+=68
    return np.array(img)

def render_video(scenes, narration, output, status, voice):
    audio_path=TEMP_DIR/"voice.mp3"
    asyncio.run(make_voice(narration, audio_path, voice))
    audio=AudioFileClip(str(audio_path)); clips=[]; overlays=[]
    per=max(3.5, audio.duration/max(1,len(scenes)))
    for i,(scene,path) in enumerate(scenes):
        status(f"Editing scene {i+1}/{len(scenes)}...")
        raw=VideoFileClip(str(path), audio=False)
        ratio=9/16
        if raw.w/raw.h > ratio:
            width=int(raw.h*ratio); left=(raw.w-width)//2; raw=raw.crop(x1=left,x2=left+width)
        else:
            height=int(raw.w/ratio); top=max(0,(raw.h-height)//2); raw=raw.crop(y1=top,y2=top+height)
        raw=raw.resize(height=1920)
        if raw.w>1080: raw=raw.crop(x1=(raw.w-1080)//2,x2=(raw.w+1080)//2)
        raw=raw.resize((1080,1920)).without_audio()
        start=i*per; duration=min(per,max(0.5,audio.duration-start))
        if duration<=0: raw.close(); continue
        raw=raw.subclip(0,min(duration,raw.duration))
        if raw.duration<duration: raw=raw.loop(duration=duration)
        clips.append(raw.set_duration(duration))
        overlays.append(ImageClip(caption_image(scene)).set_start(start).set_duration(duration).set_position(("center",1450)))
    if not clips: raise RuntimeError("No video clips were assembled.")
    base=concatenate_videoclips(clips,method="compose").set_audio(audio).subclip(0,min(sum(c.duration for c in clips),audio.duration))
    final=CompositeVideoClip([base]+overlays,size=(1080,1920)).set_duration(base.duration)
    final.write_videofile(str(output),fps=30,codec="libx264",audio_codec="aac",preset="medium",threads=4)
    final.close(); base.close(); audio.close()
    for clip in clips: clip.close()

class App:
    def __init__(self, root):
        self.root=root; root.title("FACTEX AI — Facts to Shorts"); root.geometry("780x700"); root.minsize(700,620); root.configure(bg="#10131b")
        style=ttk.Style(); style.theme_use("clam"); style.configure("TLabel",background="#10131b",foreground="#f3f4f6",font=("Segoe UI",10)); style.configure("TButton",font=("Segoe UI",10,"bold"),padding=8); style.configure("TCombobox",padding=6)
        self.q=queue.Queue()
        tk.Label(root,text="FACTEX AI",bg="#10131b",fg="white",font=("Segoe UI",26,"bold")).pack(pady=(18,0))
        tk.Label(root,text="Turn facts into vertical YouTube Shorts automatically",bg="#10131b",fg="#9ca3af",font=("Segoe UI",10)).pack(pady=(0,16))
        panel=tk.Frame(root,bg="#1b2130",padx=18,pady=16); panel.pack(fill="x",padx=22)
        self.add_label(panel,"Fact topic (optional — leave blank for a random real mystery fact)")
        self.topic=tk.Entry(panel,font=("Segoe UI",12),bg="#2b3345",fg="white",insertbackground="white",relief="flat"); self.topic.pack(fill="x",pady=(5,12),ipady=7); self.topic.insert(0,"")
        self.add_label(panel,"OpenAI API key (optional — improves script generation; footage search does not need a key)")
        self.oai=tk.Entry(panel,show="•",font=("Segoe UI",11),bg="#2b3345",fg="white",insertbackground="white",relief="flat"); self.oai.pack(fill="x",pady=(5,12),ipady=7)
        self.add_label(panel,"Narration voice")
        self.voice=ttk.Combobox(panel,values=["en-US-GuyNeural","en-US-AriaNeural","en-GB-RyanNeural","en-GB-SoniaNeural"],state="readonly"); self.voice.set("en-US-GuyNeural"); self.voice.pack(fill="x",pady=(5,12))
        self.btn=ttk.Button(panel,text="GENERATE A FACT SHORT",command=self.start); self.btn.pack(fill="x",pady=(8,0))
        self.status=tk.Label(root,text="Ready. Leave topic blank and click Generate for a random fact short.",bg="#10131b",fg="#93c5fd",font=("Segoe UI",10)); self.status.pack(pady=14)
        self.log=tk.Text(root,height=12,bg="#0b0e14",fg="#cbd5e1",insertbackground="white",relief="flat",font=("Consolas",9)); self.log.pack(fill="both",expand=True,padx=22,pady=(0,18))
        self.root.after(300,self.poll)
    def add_label(self,parent,text): tk.Label(parent,text=text,bg="#1b2130",fg="#d1d5db",font=("Segoe UI",9,"bold")).pack(anchor="w")
    def logmsg(self,msg): self.q.put(msg)
    def poll(self):
        try:
            while True:
                msg=self.q.get_nowait(); self.status.config(text=msg); self.log.insert("end",msg+"\n"); self.log.see("end")
        except queue.Empty: pass
        self.root.after(300,self.poll)
    def start(self):
        topic=self.topic.get().strip(); oai=self.oai.get().strip()
        if not topic:
            # One-click mode: select a real, prewritten fact and use its visual search phrase.
            topic=random.choice(FACTS)[2]
            self.logmsg("Random fact selected: " + topic)
        self.btn.config(state="disabled"); threading.Thread(target=self.work,args=(topic,oai,self.voice.get()),daemon=True).start()
    def work(self,topic,oai,voice):
        try:
            self.logmsg("Writing a fact script..."); script=get_script(topic,oai); (OUTPUT_DIR/"last_script.txt").write_text(script,encoding="utf-8")
            scenes=split_scenes(script); self.logmsg("Script ready. Searching for matching footage across Wikimedia Commons, NASA and YouTube...")
            queries=[]
            topic_terms = clean_search_query(topic)
            for scene in scenes:
                scene_terms = clean_search_query(scene)
                # Put the subject first; avoid long sentence-like search strings.
                queries.append(" ".join(x for x in (topic_terms, scene_terms) if x)[:140])
            found={}
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures={pool.submit(find_video,q):i for i,q in enumerate(queries)}
                for future in as_completed(futures):
                    i=futures[future]; item=future.result(); self.logmsg(f"Downloading footage {i+1}/{len(scenes)}: {item['source']} — {item.get('search_query', topic)}")
                    path=download_video(item,TEMP_DIR/f"scene_{i}"); found[i]=(scenes[i],path,item)
            ordered=[(found[i][0],found[i][1]) for i in range(len(scenes))]
            credits=[]
            for i in range(len(scenes)):
                item=found[i][2]; credits.append(f"Scene {i+1}: {item['title']} | Source: {item['source']} | Creator: {item['creator']} | License/notes: {item['license']} | {item['page']}")
            (OUTPUT_DIR/"source_credits.txt").write_text("\n".join(credits),encoding="utf-8")
            out=OUTPUT_DIR/f"FACTEX_{re.sub(r'[^a-zA-Z0-9]+','_',topic)[:30]}.mp4"
            self.logmsg("Rendering 1080 × 1920 video. This may take several minutes..."); render_video(ordered,script,out,self.logmsg,voice)
            self.logmsg("DONE! Saved: "+str(out)); self.root.after(0,lambda:messagebox.showinfo("Your Short is ready",f"Video saved here:\n{out}\n\nFootage credits saved in source_credits.txt"))
        except Exception as exc:
            self.logmsg("ERROR: "+str(exc)); self.root.after(0,lambda e=str(exc):messagebox.showerror("Generation failed",e))
        finally: self.root.after(0,lambda:self.btn.config(state="normal"))

if __name__=="__main__":
    root=tk.Tk(); app=App(root); root.mainloop()
