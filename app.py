import os, sqlite3, threading, json
import urllib.request
import urllib.parse
import urllib.error
import time
from datetime import datetime, timezone
from pathlib import Path
from flask import Flask, request, jsonify, render_template, send_from_directory
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
UPLOAD_DIR = BASE / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
DB_PATH = BASE / "paradis.db"
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_KEY = os.getenv("ADMIN_KEY", "change-this-admin-key")
PORT = int(os.getenv("PORT", "5000"))
SUBJECTS = ["Biology", "Chemistry", "Physics", "Mathematics", "English"]
ALLOWED_EXT = {"pdf", "png", "jpg", "jpeg", "webp", "txt", "doc", "docx", "ppt", "pptx"}
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    bank = json.loads((BASE / "question_bank.json").read_text(encoding="utf-8"))
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, subject TEXT NOT NULL,
            grade TEXT NOT NULL DEFAULT 'Grade 11', body TEXT DEFAULT '', file_name TEXT DEFAULT '',
            original_name TEXT DEFAULT '', source TEXT DEFAULT '', created_at TEXT NOT NULL,
            approved INTEGER DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS quizzes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT NOT NULL, question TEXT NOT NULL,
            a TEXT NOT NULL, b TEXT NOT NULL, c TEXT NOT NULL, d TEXT NOT NULL,
            answer TEXT NOT NULL, explanation TEXT DEFAULT '', difficulty TEXT DEFAULT 'Medium')""")
        cols = [r["name"] for r in c.execute("PRAGMA table_info(quizzes)").fetchall()]
        if "difficulty" not in cols:
            c.execute("ALTER TABLE quizzes ADD COLUMN difficulty TEXT DEFAULT 'Medium'")
        count = c.execute("SELECT COUNT(*) FROM quizzes").fetchone()[0]
        if count < 150:
            c.execute("DELETE FROM quizzes")
            for subject, items in bank.items():
                for item in items:
                    opts = item["choices"]
                    c.execute("""INSERT INTO quizzes(subject,question,a,b,c,d,answer,explanation,difficulty)
                        VALUES(?,?,?,?,?,?,?,?,?)""",
                        (subject,item["question"],opts[0],opts[1],opts[2],opts[3],
                         item["answer"],item["explanation"],item["difficulty"]))

def detect_subject(text):
    t = (text or "").lower()
    terms = {
      "Biology":["biology","enzyme","cell","organism","photosynthesis","genetics","ecology","anatomy"],
      "Chemistry":["chemistry","chemical","atom","molecule","reaction","bond","acid","base","periodic"],
      "Physics":["physics","force","motion","velocity","acceleration","energy","electric","wave","gravity"],
      "Mathematics":["mathematics","math","algebra","equation","matrix","function","geometry","calculus","probability"],
      "English":["english","grammar","vocabulary","reading","writing","verb","noun","comprehension","literature"]}
    scores={s:sum(1 for term in words if term in t) for s,words in terms.items()}
    best=max(scores,key=scores.get)
    return best if scores[best] else "Uncategorized"

def add_material(title, subject, body="", file_name="", original_name="", source=""):
    if subject not in SUBJECTS: subject=detect_subject(title+" "+body)
    with db() as c:
        cur=c.execute("""INSERT INTO materials(title,subject,grade,body,file_name,original_name,source,created_at,approved)
          VALUES(?,?,?,?,?,?,?,?,1)""",(title[:180] or "Untitled material",subject,"Grade 11",body[:12000],
          file_name,original_name,source,datetime.now(timezone.utc).isoformat()))
        return cur.lastrowid

@app.get("/")
def home(): return render_template("index.html",subjects=SUBJECTS)

@app.get("/manifest.json")
def manifest():
    return jsonify({"name":"PARADIS","short_name":"PARADIS","start_url":"/","display":"standalone",
      "background_color":"#0b1220","theme_color":"#14233d",
      "icons":[{"src":"/static/icon.svg","sizes":"any","type":"image/svg+xml"}]})

@app.get("/sw.js")
def sw(): return send_from_directory(BASE/"static","sw.js",mimetype="application/javascript")

@app.get("/api/materials")
def materials():
    subject=request.args.get("subject","")
    with db() as c:
        if subject in SUBJECTS:
            rows=c.execute("SELECT * FROM materials WHERE subject=? AND approved=1 ORDER BY id DESC",(subject,)).fetchall()
        else: rows=c.execute("SELECT * FROM materials WHERE approved=1 ORDER BY id DESC").fetchall()
    return jsonify([dict(r) for r in rows])

@app.get("/api/quizzes")
def quizzes():
    subject=request.args.get("subject","")
    if subject not in SUBJECTS: return jsonify({"error":"Choose a subject."}),400
    with db() as c:
        rows=c.execute("SELECT id,subject,question,a,b,c,d,difficulty FROM quizzes WHERE subject=? ORDER BY id",(subject,)).fetchall()
    return jsonify([dict(r) for r in rows])

@app.post("/api/check-answer")
def check_answer():
    data=request.get_json(silent=True) or {}
    try: qid=int(data.get("id"))
    except (TypeError,ValueError): return jsonify({"error":"Invalid question."}),400
    choice=str(data.get("answer","")).upper()
    if choice not in {"A","B","C","D"}: return jsonify({"error":"Choose A, B, C or D."}),400
    with db() as c: row=c.execute("SELECT answer,explanation FROM quizzes WHERE id=?",(qid,)).fetchone()
    if not row: return jsonify({"error":"Question not found."}),404
    return jsonify({"correct":choice==row["answer"],"correct_answer":row["answer"],"explanation":row["explanation"]})

@app.post("/api/upload")
def upload():
    if request.headers.get("X-Admin-Key","")!=ADMIN_KEY: return jsonify({"error":"Admin key required"}),401
    f=request.files.get("file")
    if not f or not f.filename: return jsonify({"error":"Choose a file"}),400
    original=f.filename; ext=original.rsplit(".",1)[-1].lower() if "." in original else ""
    if ext not in ALLOWED_EXT: return jsonify({"error":"File type not supported"}),400
    stored=datetime.now().strftime("%Y%m%d%H%M%S%f")+"_"+secure_filename(original)
    f.save(UPLOAD_DIR/stored)
    title=request.form.get("title") or original; body=request.form.get("text","")
    subject=request.form.get("subject") or detect_subject(title+" "+body)
    mid=add_material(title,subject,body,stored,original,"PARADIS admin upload")
    return jsonify({"ok":True,"id":mid,"subject":subject})

@app.get("/files/<path:name>")
def files(name): return send_from_directory(UPLOAD_DIR,name,as_attachment=False)

@app.get("/admin")
def admin(): return render_template("admin.html",subjects=SUBJECTS)

@app.get("/health")
def health():
    with db() as c: total=c.execute("SELECT COUNT(*) FROM quizzes").fetchone()[0]
    return jsonify({"ok":True,"service":"PARADIS","telegram_configured":bool(BOT_TOKEN),"quiz_questions":total})

def start_telegram():
    if not BOT_TOKEN:
        print("BOT_TOKEN not set; Telegram bot is disabled."); return
    try:
        from telegram import Update
        from telegram.ext import Application,CommandHandler,MessageHandler,ContextTypes,filters
        async def start(update:Update,context:ContextTypes.DEFAULT_TYPE):
            await update.message.reply_text("Welcome to PARADIS Grade 11! Forward educational text, PDFs or images here.")
        async def receive(update:Update,context:ContextTypes.DEFAULT_TYPE):
            msg=update.effective_message; text=msg.caption or msg.text or ""
            subject=detect_subject(text); title=text.splitlines()[0][:150] if text.strip() else "Telegram material"
            file_name=original_name=""
            if msg.document:
                original_name=msg.document.file_name or "telegram_document"
                ext=original_name.rsplit(".",1)[-1].lower() if "." in original_name else ""
                if ext in ALLOWED_EXT:
                    tgfile=await context.bot.get_file(msg.document.file_id)
                    file_name=datetime.now().strftime("%Y%m%d%H%M%S%f")+"_"+secure_filename(original_name)
                    await tgfile.download_to_drive(custom_path=str(UPLOAD_DIR/file_name))
            elif msg.photo:
                tgfile=await context.bot.get_file(msg.photo[-1].file_id)
                file_name=datetime.now().strftime("%Y%m%d%H%M%S%f")+"_telegram_photo.jpg"
                original_name="telegram_photo.jpg"
                await tgfile.download_to_drive(custom_path=str(UPLOAD_DIR/file_name))
            mid=add_material(title,subject,text,file_name,original_name,"Telegram forwarded message")
            await msg.reply_text(f"Received by PARADIS! Category: {subject} | Grade 11 | ID: {mid}")
        application=Application.builder().token(BOT_TOKEN).build()
        application.add_handler(CommandHandler("start",start))
        application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND,receive))
        application.run_polling(drop_pending_updates=True)
    except Exception as e: print("Telegram bot stopped:",repr(e))

if __name__=="__main__":
    init_db()
    if BOT_TOKEN: threading.Thread(target=start_telegram,daemon=True).start()
    app.run(host="0.0.0.0",port=PORT)
