import os
import time
import sqlite3
import secrets
import threading
import requests
from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from cryptography.fernet import Fernet

app = FastAPI()
IST = timezone(timedelta(hours=5, minutes=30))
BASE_URL = "https://rgipterp.in/api"

SECRET_KEY = os.environ.get("APP_SECRET_KEY", Fernet.generate_key().decode()).encode()
cipher = Fernet(SECRET_KEY)
DB_PATH = "users.db"


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS students (
                roll_no TEXT PRIMARY KEY,
                enc_password TEXT NOT NULL,
                ntfy_topic TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                active INTEGER DEFAULT 1
            )
        """)


init_db()


def login_to_lms(roll_no: str, password: str):
    """Tries valid RGIPT LMS login endpoints and returns an authenticated Session."""
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8a) AppleWebKit/537.36",
        "Accept": "application/json",
        "Content-Type": "application/json",
    })
    endpoints = [
        f"{BASE_URL}/student/login",
        f"{BASE_URL}/auth/login",
        f"{BASE_URL}/users/login",
        f"{BASE_URL}/login",
    ]
    payloads = [
        {"username": roll_no, "password": password},
        {"rollNo": roll_no, "password": password},
    ]

    last_status = None
    for url in endpoints:
        for payload in payloads:
            try:
                res = s.post(url, json=payload, timeout=12)
                last_status = f"{res.status_code} at {url}"
                if res.status_code in (200, 201):
                    data = res.json()
                    token = (
                        data.get("token")
                        or data.get("accessToken")
                        or (data.get("data") or {}).get("token")
                    )
                    if token:
                        s.headers["Authorization"] = f"Bearer {token}"
                    return s, None
                elif res.status_code == 404:
                    break  # Try next endpoint URL
            except Exception as e:
                last_status = str(e)

    return None, last_status


@app.get("/", response_class=HTMLResponse)
def home(msg: str = ""):
    alert_html = f"<div style='background:#d1fae5;color:#065f46;padding:12px;border-radius:8px;margin-bottom:16px;'>{msg}</div>" if msg else ""
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>RGIPT Quiz Alert Portal</title>
        <style>
            body {{ font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; display: flex; justify-content: center; padding: 24px; }}
            .card {{ background: #1e293b; padding: 24px; border-radius: 14px; width: 100%; max-width: 420px; box-shadow: 0 10px 25px rgba(0,0,0,0.3); }}
            h2 {{ margin-top: 0; color: #38bdf8; }}
            label {{ display: block; margin: 12px 0 4px; font-size: 14px; color: #cbd5e1; }}
            input {{ width: 100%; padding: 10px; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: white; box-sizing: border-box; }}
            .row {{ display: flex; gap: 10px; }}
            .row div {{ flex: 1; }}
            button {{ width: 100%; margin-top: 20px; padding: 12px; background: #0284c7; color: white; border: none; border-radius: 8px; font-size: 16px; font-weight: bold; cursor: pointer; }}
            button:hover {{ background: #0369a1; }}
        </style>
    </head>
    <body>
        <div class="card">
            <h2>RGIPT Quiz Notifier</h2>
            <p style="font-size:13px;color:#94a3b8;">Get instant 3-burst alarms the second your instructor publishes or starts a quiz.</p>
            {alert_html}
            <form method="post" action="/register">
                <label>Roll Number</label>
                <input type="text" name="roll_no" placeholder="e.g., 24CS2025" required>
                
                <label>RGIPT LMS Password</label>
                <input type="password" name="password" placeholder="Enter LMS password" required>
                
                <div class="row">
                    <div>
                        <label>Start Monitoring</label>
                        <input type="time" name="start_time" value="08:00" required>
                    </div>
                    <div>
                        <label>Pause Monitoring</label>
                        <input type="time" name="end_time" value="20:00" required>
                    </div>
                </div>
                
                <button type="submit">Save & Activate Monitor</button>
            </form>
        </div>
    </body>
    </html>
    """


@app.post("/register", response_class=HTMLResponse)
def register(
    roll_no: str = Form(...),
    password: str = Form(...),
    start_time: str = Form(...),
    end_time: str = Form(...),
):
    roll_clean = roll_no.strip().upper()
    enc_pwd = cipher.encrypt(password.encode()).decode()
    topic = f"rgipt_{roll_clean.lower()}_{secrets.token_hex(4)}"

    with sqlite3.connect(DB_PATH) as conn:
        existing = conn.execute("SELECT ntfy_topic FROM students WHERE roll_no = ?", (roll_clean,)).fetchone()
        if existing:
            topic = existing[0]
        conn.execute("""
            INSERT INTO students (roll_no, enc_password, ntfy_topic, start_time, end_time, active)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(roll_no) DO UPDATE SET
                enc_password=excluded.enc_password,
                start_time=excluded.start_time,
                end_time=excluded.end_time,
                active=1
        """, (roll_clean, enc_pwd, topic, start_time, end_time))

    return f"""
    <!DOCTYPE html>
    <html>
    <head><meta name="viewport" content="width=device-width, initial-scale=1"></head>
    <body style="font-family:system-ui;background:#0f172a;color:white;padding:24px;display:flex;justify-content:center;">
        <div style="background:#1e293b;padding:24px;border-radius:14px;max-width:420px;width:100%;">
            <h2 style="color:#4ade80;">Monitor Activated for {roll_clean}!</h2>
            <p>Active daily from <b>{start_time}</b> to <b>{end_time} IST</b>.</p>
            <p><b>Step 1:</b> Install the free <b>ntfy</b> app on your phone.</p>
            <p><b>Step 2:</b> Subscribe to your private topic:<br>
            <code style="display:block;background:#0f172a;padding:10px;border-radius:6px;margin-top:8px;color:#38bdf8;">{topic}</code></p>
            <p style="margin-top:16px;"><a href="/test-alert/{roll_clean}" style="color:#38bdf8;font-weight:bold;">Run Test Alarm Now &rarr;</a></p>
            <a href="/" style="color:#94a3b8;font-size:14px;">&larr; Update settings</a>
        </div>
    </body>
    </html>
    """


@app.get("/health")
def health():
    return {"status": "ok"}


def send_ntfy(topic, title, body, priority="high", bursts=1):
    for i in range(1, bursts + 1):
        t = f"{title} ({i}/{bursts})" if bursts > 1 else title
        try:
            requests.post(
                f"https://ntfy.sh/{topic}",
                data=body.encode("utf-8"),
                headers={"Title": t, "Priority": priority, "Tags": "rotating_light" if bursts > 1 else "bell"},
                timeout=10,
            )
            if bursts > 1 and i < bursts:
                time.sleep(2)
        except Exception:
            pass


@app.get("/test-alert/{roll_no}")
def test_alert(roll_no: str):
    roll_clean = roll_no.strip().upper()
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT enc_password, ntfy_topic, start_time, end_time FROM students WHERE roll_no = ?",
            (roll_clean,),
        ).fetchone()

    if not row:
        return {"ok": False, "error": "Roll number not registered yet. Submit the form on / first."}

    enc_pwd, topic, start_t, end_t = row
    try:
        pwd = cipher.decrypt(enc_pwd.encode()).decode()
        s, err = login_to_lms(roll_clean, pwd)
        if not s:
            return {"ok": False, "error": f"LMS login failed ({err})."}

        q_res = s.get(f"{BASE_URL}/student/quizzes", timeout=12)
        data = q_res.json()
        quizzes = data if isinstance(data, list) else data.get("quizzes") or data.get("data") or []

        send_ntfy(
            topic,
            f"TEST ALARM: {roll_clean}",
            f"LMS login verified ({len(quizzes)} past quizzes found). Active window: {start_t}-{end_t} IST.",
            priority="max",
            bursts=3,
        )
        return {
            "ok": True,
            "lms_login": "success",
            "quizzes_fetched": len(quizzes),
            "ntfy_topic": topic,
            "active_window": f"{start_t} to {end_t} IST",
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


# --- BACKGROUND MULTI-USER MONITOR ---
sessions = {}
known_quizzes = {}


def poll_loop():
    while True:
        now = datetime.now(IST)
        curr_hhmm = now.strftime("%H:%M")

        with sqlite3.connect(DB_PATH) as conn:
            users = conn.execute(
                "SELECT roll_no, enc_password, ntfy_topic, start_time, end_time FROM students WHERE active = 1"
            ).fetchall()

        for roll_no, enc_pwd, topic, start_t, end_t in users:
            if not (start_t <= curr_hhmm <= end_t):
                continue

            try:
                if roll_no not in sessions:
                    pwd = cipher.decrypt(enc_pwd.encode()).decode()
                    s, _ = login_to_lms(roll_no, pwd)
                    if s:
                        sessions[roll_no] = s
                    else:
                        continue

                res = sessions[roll_no].get(f"{BASE_URL}/student/quizzes", timeout=12)
                if res.status_code in (401, 403):
                    sessions.pop(roll_no, None)
                    continue

                data = res.json()
                quizzes = data if isinstance(data, list) else data.get("quizzes") or data.get("data") or []
                user_cache = known_quizzes.setdefault(roll_no, {})

                for q in quizzes:
                    qid = str(q.get("_id") or q.get("id"))
                    title = q.get("title") or "Quiz"
                    status = str(q.get("status") or "").upper()
                    attempted = bool(q.get("attempted") or status in ("ATTEMPTED", "SUBMITTED"))

                    if user_cache.get(qid) != status:
                        first_seen = qid not in user_cache
                        user_cache[qid] = status
                        if attempted:
                            continue

                        if status in ("LIVE", "STARTED", "ACTIVE"):
                            send_ntfy(topic, f"QUIZ LIVE: {title}", "Open RGIPT LMS immediately!", priority="max", bursts=3)
                        elif status == "PUBLISHED" and not first_seen:
                            send_ntfy(topic, f"Quiz Published: {title}", "Published and waiting to start.", priority="high", bursts=1)
            except Exception:
                sessions.pop(roll_no, None)

        time.sleep(15)


threading.Thread(target=poll_loop, daemon=True).start()
