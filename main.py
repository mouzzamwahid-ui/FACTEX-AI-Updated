import os, re, json, random, asyncio, threading, queue, subprocess, shutil, sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import requests
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from moviepy.editor import VideoFileClip, AudioFileClip, ImageClip, concatenate_videoclips
import edge_tts

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
OUTPUT_DIR = APP_DIR / "output"
TEMP_DIR = APP_DIR / "temp"
OUTPUT_DIR.mkdir(exist_ok=True)
TEMP_DIR.mkdir(exist_ok=True)

FACTS = [
    ("space", "A day on Venus is longer than its year. Venus takes about 243 Earth days to rotate once, but only about 225 Earth days to orbit the Sun.", "venus planet rotation space"),
    ("ocean", "The ocean is still largely unexplored. Much of the deep seafloor has never been directly observed, and new species are still being discovered.", "deep ocean underwater sea creatures"),
    ("animals", "Octopuses have three hearts. Two pump blood to the gills, while the third pumps it to the rest of the body.", "octopus underwater close up"),
    ("science", "Lightning can heat the air around it to temperatures hotter than the surface of the Sun for a brief moment.", "lightning storm dramatic"),
    ("history", "The Great Wall of China is not one unbroken wall. It is a network of fortifications built and rebuilt by different dynasties.", "great wall china aerial"),
    ("nature", "A group of flamingos is called a flamboyance. Their pink color comes largely from pigments in the food they eat.", "flamingos lake nature"),
    ("human body", "Your bones are living tissue. They constantly break down and rebuild, helping your skeleton adapt throughout your life.", "human skeleton anatomy medical"),
    ("earth", "Earth is not a perfect sphere. Its rotation makes it bulge slightly around the equator.", "planet earth from space"),
    ("animals", "Wombats produce cube-shaped poop. The shape forms inside their intestines and helps keep it from rolling away.", "wombat wildlife"),
    ("space", "Neutron stars are so dense that a tiny amount of their material would have an enormous mass on Earth.", "neutron star space illustration"),
]

def get_script(topic, openai_key=""):
    if openai_key.strip():
        try:
            from openai import OpenAI
            client = OpenAI(api_key=openai_key.strip())
            prompt = ("Write one accurate, engaging 30-60 second YouTube Shorts fact narration about: "
                      f"{topic}. 5 short scene paragraphs, strong 1-sentence hook, accessible language. "
                      "Avoid unsupported claims. Return ONLY the narration, no headings.")
            r = client.chat.completions.create(model="gpt-4o-mini", messages=[{"role":"user","content":prompt}], temperature=0.7)
            return r.choices[0].message.content.strip()
        except Exception as e:
            raise RuntimeError("OpenAI script generation failed: " + str(e))
    match = next((f for f in FACTS if topic.lower() in f[0] or topic.lower() in f[2]), None)
    if match:
        return match[1]
    return f"Here is a fascinating fact about {topic}. The world is full of surprising details, and this subject has more to it than most people expect. Take a closer look, because the science and history behind {topic} can change how you see the world."

def split_scenes(script):
    bits = [x.strip() for x in re.split(r'(?<=[.!?])\s+', script) if x.strip()]
    if len(bits) < 3:
        words = script.split()
        size = max(1, len(words)//4)
        bits = [" ".join(words[i:i+size]) for i in range(0,len(words),size)]
    return bits[:7]

def search_pexels(query, api_key):
    headers = {"Authorization": api_key}
    r = requests.get("https://api.pexels.com/videos/search", headers=headers,
                     params={"query":query, "per_page":12, "orientation":"portrait"}, timeout=30)
    r.raise_for_status()
    data = r.json().get("videos", [])
    if not data:
        r = requests.get("https://api.pexels.com/videos/search", headers=headers,
                         params={"query":query, "per_page":12}, timeout=30)
        r.raise_for_status()
        data = r.json().get("videos", [])
    if not data: raise RuntimeError(f"No Pexels footage found for: {query}")
    candidates=[]
    for v in data:
        for f in v.get("video_files", []):
            if f.get("file_type")=="video/mp4" and f.get("width",0)>=720:
                candidates.append((f.get("width",0)*f.get("height",0), f["link"]))
    if not candidates: raise RuntimeError(f"No downloadable MP4 found for: {query}")
    candidates.sort(reverse=True)
    return candidates[0][1]

def download(url, dest):
    with requests.get(url, stream=True, timeout=90) as r:
        r.raise_for_status()
        with open(dest,"wb") as f:
            for chunk in r.iter_content(1024*1024):
                if chunk: f.write(chunk)

async def make_voice(text, path, voice):
    await edge_tts.Communicate(text, voice).save(str(path))

def caption_image(text, size=(1080,260)):
    img=Image.new("RGBA",size,(0,0,0,0)); d=ImageDraw.Draw(img)
    try: font=ImageFont.truetype("arialbd.ttf",54)
    except: font=ImageFont.load_default()
    # wrap to max width
    words=text.split(); lines=[]; line=""
    for w in words:
        test=(line+" "+w).strip()
        if d.textbbox((0,0),test,font=font)[2] < 980: line=test
        else:
            if line: lines.append(line)
            line=w
    if line: lines.append(line)
    lines=lines[:3]
    y=20
    for line in lines:
        box=d.textbbox((0,0),line,font=font); x=(1080-(box[2]-box[0]))//2
        d.text((x+3,y+3),line,font=font,fill=(0,0,0,230),stroke_width=4,stroke_fill=(0,0,0,240))
        d.text((x,y),line,font=font,fill=(255,255,255,255),stroke_width=2,stroke_fill=(10,10,10,255))
        y += 68
    return np.array(img)

def render_video(scenes, narration, output, status, voice):
    audio_path=TEMP_DIR/"voice.mp3"
    asyncio.run(make_voice(narration,audio_path,voice))
    audio=AudioFileClip(str(audio_path))
    clips=[]; overlays=[]
    per=max(3.5, audio.duration/max(1,len(scenes)))
    for i,(scene,path) in enumerate(scenes):
        status(f"Editing scene {i+1}/{len(scenes)}...")
        raw=VideoFileClip(str(path), audio=False)
        # crop to 9:16, fill full frame
        target_ratio=9/16
        if raw.w/raw.h > target_ratio:
            nw=int(raw.h*target_ratio); x=(raw.w-nw)//2
            raw=raw.crop(x1=x,x2=x+nw)
        else:
            nh=int(raw.w/target_ratio); y=max(0,(raw.h-nh)//2)
            raw=raw.crop(y1=y,y2=y+nh)
        raw=raw.resize(height=1920)
        if raw.w>1080: raw=raw.crop(x1=(raw.w-1080)//2,x2=(raw.w+1080)//2)
        raw=raw.resize((1080,1920)).without_audio()
        start=i*per
        duration=min(per, max(0.5,audio.duration-start))
        if duration<=0: raw.close(); continue
        raw=raw.subclip(0,min(duration,raw.duration))
        if raw.duration<duration: raw=raw.loop(duration=duration)
        clips.append(raw.set_duration(duration))
        cap=ImageClip(caption_image(scene)).set_start(start).set_duration(duration).set_position(("center",1450))
        overlays.append(cap)
    if not clips: raise RuntimeError("No video clips were assembled.")
    video=concatenate_videoclips(clips,method="compose")
    video=video.set_audio(audio).subclip(0,min(video.duration,audio.duration))
    from moviepy.editor import CompositeVideoClip
    final=CompositeVideoClip([video]+overlays, size=(1080,1920)).set_duration(video.duration)
    final.write_videofile(str(output), fps=30, codec="libx264", audio_codec="aac", preset="medium", threads=4)
    final.close(); video.close(); audio.close()
    for c in clips: c.close()

class App:
    def __init__(self, root):
        self.root=root; root.title("FACTEX AI — Facts to Shorts"); root.geometry("780x690"); root.minsize(700,620)
        root.configure(bg="#10131b")
        style=ttk.Style(); style.theme_use("clam")
        style.configure("TLabel",background="#10131b",foreground="#f3f4f6",font=("Segoe UI",10))
        style.configure("TButton",font=("Segoe UI",10,"bold"),padding=8)
        style.configure("TEntry",padding=7)
        style.configure("TCombobox",padding=6)
        self.q=queue.Queue()
        tk.Label(root,text="FACTEX AI",bg="#10131b",fg="#ffffff",font=("Segoe UI",26,"bold")).pack(pady=(18,0))
        tk.Label(root,text="Turn facts into vertical YouTube Shorts automatically",bg="#10131b",fg="#9ca3af",font=("Segoe UI",10)).pack(pady=(0,16))
        panel=tk.Frame(root,bg="#1b2130",padx=18,pady=16); panel.pack(fill="x",padx=22)
        self.add_label(panel,"Fact topic (e.g. octopus, space, ancient history)")
        self.topic=tk.Entry(panel,font=("Segoe UI",12),bg="#2b3345",fg="white",insertbackground="white",relief="flat")
        self.topic.pack(fill="x",pady=(5,12),ipady=7); self.topic.insert(0,"space")
        self.add_label(panel,"Pexels API key (required for footage)")
        self.pex=tk.Entry(panel,show="•",font=("Segoe UI",11),bg="#2b3345",fg="white",insertbackground="white",relief="flat")
        self.pex.pack(fill="x",pady=(5,12),ipady=7)
        self.add_label(panel,"OpenAI API key (optional — improves fact/script generation)")
        self.oai=tk.Entry(panel,show="•",font=("Segoe UI",11),bg="#2b3345",fg="white",insertbackground="white",relief="flat")
        self.oai.pack(fill="x",pady=(5,12),ipady=7)
        self.add_label(panel,"Narration voice")
        self.voice=ttk.Combobox(panel,values=["en-US-GuyNeural","en-US-AriaNeural","en-GB-RyanNeural","en-GB-SoniaNeural","es-ES-AlvaroNeural","de-DE-ConradNeural"],state="readonly")
        self.voice.set("en-US-GuyNeural"); self.voice.pack(fill="x",pady=(5,12))
        self.btn=ttk.Button(panel,text="GENERATE MY FACTS SHORT",command=self.start); self.btn.pack(fill="x",pady=(8,0))
        self.status=tk.Label(root,text="Ready. Enter a topic and your Pexels API key.",bg="#10131b",fg="#93c5fd",font=("Segoe UI",10))
        self.status.pack(pady=14)
        self.log=tk.Text(root,height=12,bg="#0b0e14",fg="#cbd5e1",insertbackground="white",relief="flat",font=("Consolas",9))
        self.log.pack(fill="both",expand=True,padx=22,pady=(0,18))
        self.root.after(300,self.poll)
    def add_label(self,parent,text):
        tk.Label(parent,text=text,bg="#1b2130",fg="#d1d5db",font=("Segoe UI",9,"bold")).pack(anchor="w")
    def logmsg(self,msg):
        self.q.put(msg)
    def poll(self):
        try:
            while True:
                msg=self.q.get_nowait()
                self.status.config(text=msg); self.log.insert("end",msg+"\n"); self.log.see("end")
        except queue.Empty: pass
        self.root.after(300,self.poll)
    def start(self):
        topic=self.topic.get().strip(); pex=self.pex.get().strip(); oai=self.oai.get().strip()
        if not topic or not pex:
            messagebox.showwarning("Missing information","Enter a topic and a Pexels API key first."); return
        self.btn.config(state="disabled")
        threading.Thread(target=self.work,args=(topic,pex,oai,self.voice.get()),daemon=True).start()
    def work(self,topic,pex,oai,voice):
        try:
            self.logmsg("Writing a short fact script...")
            script=get_script(topic,oai)
            (OUTPUT_DIR/"last_script.txt").write_text(script,encoding="utf-8")
            scenes=split_scenes(script)
            self.logmsg("Script ready: "+script)
            assets=[]
            for i,scene in enumerate(scenes):
                query=topic+" "+ " ".join(scene.split()[:5]) + " cinematic"
                self.logmsg(f"Finding licensed stock footage for scene {i+1}/{len(scenes)}...")
                url=search_pexels(query,pex)
                path=TEMP_DIR/f"scene_{i}.mp4"
                download(url,path); assets.append((scene,path))
            out=OUTPUT_DIR/f"FACTEX_{re.sub(r'[^a-zA-Z0-9]+','_',topic)[:30]}.mp4"
            self.logmsg("Rendering 1080 × 1920 video. This may take several minutes...")
            render_video(assets,script,out,self.logmsg,voice)
            self.logmsg("DONE! Saved: "+str(out))
            self.root.after(0,lambda: messagebox.showinfo("Your Short is ready",f"Video saved here:\n{out}"))
        except Exception as e:
            self.logmsg("ERROR: "+str(e))
            self.root.after(0,lambda: messagebox.showerror("Generation failed",str(e)))
        finally:
            self.root.after(0,lambda: self.btn.config(state="normal"))

if __name__=="__main__":
    root=tk.Tk(); app=App(root); root.mainloop()
