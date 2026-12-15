from fastapi import FastAPI, Form, UploadFile, File, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
import sqlite3, os, shutil, csv, io, html, secrets, hashlib
from datetime import datetime

app = FastAPI()
DB_NAME = "petitions.db"
UPLOAD_DIR = "uploads"
STATIC_DIR = "static"

# ==========================================
# ตั้งค่าบัญชีและความปลอดภัย (แก้ไขรหัสผ่านได้ที่นี่)
# ==========================================
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin1234"       # รหัสผ่านสำหรับเจ้าหน้าที่
STUDENT_DEFAULT_PASS = "1234"     # รหัสผ่านกลางสำหรับนักศึกษา (ใช้คู่กับรหัสนักศึกษา)
COLLEGE_NAME = "วิทยาลัยเทคนิคสว่างแดนดิน"

# เก็บ Session Token ที่ล็อกอินสำเร็จในหน่วยความจำ (ปลอดภัยกว่าค่าตายตัว)
ACTIVE_SESSIONS = {}  # token -> {"role": "admin"|"student", "user_id": "..."}

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

def init_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS petitions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname TEXT NOT NULL,
            student_id TEXT NOT NULL,
            class_level TEXT DEFAULT '',
            major TEXT DEFAULT '',
            subject TEXT DEFAULT '',
            topic TEXT NOT NULL,
            detail TEXT NOT NULL,
            attachment TEXT DEFAULT '',
            status TEXT DEFAULT 'รอดำเนินการ',
            created_at TEXT NOT NULL
        )
    """)
    cols = [row[1] for row in conn.execute("PRAGMA table_info(petitions)").fetchall()]
    for col_name in ["attachment", "class_level", "major", "subject"]:
        if col_name not in cols:
            conn.execute(f"ALTER TABLE petitions ADD COLUMN {col_name} TEXT DEFAULT ''")
    conn.commit()
    conn.close()

init_db()

def get_current_user(request: Request):
    token = request.cookies.get("session_token")
    if token and token in ACTIVE_SESSIONS:
        return ACTIVE_SESSIONS[token]
    return None

def get_logo_html() -> str:
    for fname in sorted(os.listdir(STATIC_DIR)):
        if fname.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".jfif")):
            ts = int(os.path.getmtime(os.path.join(STATIC_DIR, fname)))
            return f'<img src="/static/{fname}?v={ts}" alt="ตราวิทยาลัยเทคนิคสว่างแดนดิน" class="w-16 h-16 md:w-20 md:h-20 object-contain rounded-full bg-white p-1 shadow-md border-2 border-amber-400 shrink-0">'
    return ""

# ==========================================
# หน้าจอ Login หลัก (บังคับล็อกอินก่อนเข้าใช้งาน)
# ==========================================
LOGIN_TEMPLATE = """
<!DOCTYPE html>
<html lang="th">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>เข้าสู่ระบบ - {COLLEGE_NAME}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Sarabun:wght@300;400;600;700&display=swap" rel="stylesheet">
    <style>body { font-family: 'Sarabun', sans-serif; }</style>
</head>
<body class="bg-gradient-to-br from-red-950 via-red-900 to-amber-900 min-h-screen flex items-center justify-center p-4">
    <div class="bg-white w-full max-w-md rounded-2xl shadow-2xl overflow-hidden border-t-4 border-amber-400">
        <div class="bg-red-900 text-white p-6 text-center flex flex-col items-center">
            {LOGO_HTML}
            <h1 class="text-xl font-bold text-amber-300 mt-3">{COLLEGE_NAME}</h1>
            <p class="text-sm text-amber-100/90">ระบบยื่นคำร้องออนไลน์ (Online Petition System)</p>
        </div>

        <div class="p-6 space-y-4">
            {ERROR_BOX}
            <form action="/login" method="post" class="space-y-4">
                <div>
                    <label class="block text-sm font-bold text-slate-700 mb-1">ประเภทผู้ใช้งาน</label>
                    <select name="role" id="roleSelect" onchange="toggleHint()" class="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-red-600">
                        <option value="student">นักศึกษา (ยื่นคำร้อง / ติดตามผล)</option>
                        <option value="admin">เจ้าหน้าที่ / ผู้ดูแลระบบ</option>
                    </select>
                </div>

                <div>
                    <label id="userLabel" class="block text-sm font-bold text-slate-700 mb-1">รหัสประจำตัวนักศึกษา</label>
                    <input type="text" name="username" id="userInput" required placeholder="เช่น 6720101001"
                        class="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-red-600">
                </div>

                <div>
                    <label class="block text-sm font-bold text-slate-700 mb-1">รหัสผ่าน (Password)</label>
                    <input type="password" name="password" required placeholder="กรอกรหัสผ่าน"
                        class="w-full border border-slate-300 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-red-600">
                    <p id="passHint" class="text-xs text-slate-500 mt-1">* นักศึกษาใช้รหัสผ่านเริ่มต้น: 1234</p>
                </div>

                <button type="submit" class="w-full bg-red-800 hover:bg-red-900 text-amber-300 font-bold py-2.5 rounded-lg shadow transition">
                    เข้าสู่ระบบ
                </button>
            </form>
        </div>
    </div>

    <script>
        function toggleHint() {
            const role = document.getElementById('roleSelect').value;
            const label = document.getElementById('userLabel');
            const input = document.getElementById('userInput');
            const hint = document.getElementById('passHint');
            if (role === 'admin') {
                label.innerText = 'ชื่อผู้ใช้งานเจ้าหน้าที่ (Username)';
                input.placeholder = 'กรอกชื่อผู้ใช้เจ้าหน้าที่';
                hint.style.display = 'none';
            } else {
                label.innerText = 'รหัสประจำตัวนักศึกษา';
                input.placeholder = 'เช่น 6720101001';
                hint.style.display = 'block';
            }
        }
    </script>
</body>
</html>
"""

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="th">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ระบบยื่นคำร้องออนไลน์ - {COLLEGE_NAME}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Sarabun:wght@300;400;600;700&display=swap" rel="stylesheet">
    <style>body { font-family: 'Sarabun', sans-serif; }</style>
</head>
<body class="bg-amber-50/60 min-h-screen py-8 px-4">
    <div class="max-w-6xl mx-auto space-y-6">
        <div class="bg-gradient-to-r from-red-900 via-red-800 to-red-700 text-white p-6 rounded-xl shadow-lg border-b-4 border-amber-400 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
            <div class="flex items-center gap-4">
                {LOGO_HTML}
                <div>
                    <h1 class="text-2xl font-bold text-amber-300 drop-shadow-sm">{COLLEGE_NAME}</h1>
                    <p class="text-white text-base font-semibold mt-0.5">ระบบยื่นคำร้องออนไลน์ (Online Petition System)</p>
                    <p class="text-amber-100/90 text-xs mt-1">ยื่นคำร้อง แนบเอกสารหลักฐาน และติดตามสถานะได้ตลอด 24 ชั่วโมง</p>
                </div>
            </div>
            <div>{AUTH_BAR}</div>
        </div>

        {ALERT_BOX}

        {STUDENT_FORM_SECTION}

        {LIST_SECTION}
    </div>
</body>
</html>
"""

STUDENT_FORM_TEMPLATE = """
        <div class="bg-white p-6 rounded-xl shadow-sm border-t-4 border-red-700 border-x border-b border-amber-200">
            <h2 class="text-lg font-bold text-red-900 mb-4 border-b border-amber-200 pb-2">แบบฟอร์มยื่นคำร้องใหม่</h2>
            <form action="/submit" method="post" enctype="multipart/form-data" class="space-y-4">
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1">ชื่อ - นามสกุล</label>
                        <input type="text" name="fullname" required placeholder="ระบุชื่อและนามสกุล"
                            class="w-full border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600">
                    </div>
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1">รหัสประจำตัวนักศึกษา</label>
                        <input type="text" name="student_id" value="{LOCKED_STUDENT_ID}" {READONLY_ATTR} required placeholder="เช่น 6720101001"
                            class="w-full border border-slate-300 rounded-lg px-3 py-2 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600">
                    </div>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1">ระดับชั้น</label>
                        <input type="text" name="class_level" required placeholder="เช่น ปวช.1/1 หรือ ปวส.2/1"
                            class="w-full border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600">
                    </div>
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1">สาขาวิชา</label>
                        <input type="text" name="major" required placeholder="เช่น เทคโนโลยีสารสนเทศ / ช่างยนต์"
                            class="w-full border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600">
                    </div>
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1">รายวิชา (รหัสวิชา / ชื่อวิชา)</label>
                        <input type="text" name="subject" placeholder="เช่น 20000-1201 ภาษาอังกฤษ (ถ้ามี)"
                            class="w-full border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600">
                    </div>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1">ประเภทคำร้อง</label>
                        <select name="topic" class="w-full border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600">
                            <option value="คำร้องแก้กิจกรรม">คำร้องแก้กิจกรรม</option>
                            <option value="คำร้องแก้แถว">คำร้องแก้แถว</option>
                            <option value="คำร้องแก้ มส.">คำร้องแก้ มส.</option>
                            <option value="คำร้องแก้ ร">คำร้องแก้ ร</option>
                            <option value="คำร้องแก้ 0">คำร้องแก้ 0</option>
                            <option value="คำร้องทั่วไป">คำร้องทั่วไป</option>
                        </select>
                    </div>
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1">แนบไฟล์หลักฐาน (ถ้ามี - PDF / รูปภาพ)</label>
                        <input type="file" name="file" accept=".pdf,.png,.jpg,.jpeg,.doc,.docx"
                            class="w-full border border-slate-300 rounded-lg px-3 py-1.5 text-sm text-slate-600 file:mr-3 file:py-1 file:px-3 file:rounded-md file:border-0 file:text-xs file:font-semibold file:bg-amber-100 file:text-red-900 hover:file:bg-amber-200">
                    </div>
                </div>

                <div>
                    <label class="block text-sm font-semibold text-slate-700 mb-1">รายละเอียดคำร้อง (ระบุครูผู้สอน / ภาคเรียน / เหตุผล)</label>
                    <textarea name="detail" rows="3" required placeholder="ระบุชื่อครูผู้สอน ภาคเรียนที่เรียน และเหตุผลความประสงค์โดยละเอียด..."
                        class="w-full border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600"></textarea>
                </div>
                <button type="submit" class="bg-red-700 hover:bg-red-800 text-amber-300 font-bold px-6 py-2.5 rounded-lg shadow transition border border-red-900">
                    ส่งคำร้องเข้าระบบ
                </button>
            </form>
        </div>
"""

LIST_SECTION_TEMPLATE = """
        <div class="bg-white p-6 rounded-xl shadow-sm border-t-4 border-amber-400 border-x border-b border-amber-200 space-y-4">
            <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-3 border-b border-amber-200 pb-3">
                <h2 class="text-lg font-bold text-red-900">{TABLE_TITLE}</h2>
                {EXPORT_BTN}
            </div>

            {SEARCH_BAR}

            <div class="overflow-x-auto">
                <table class="w-full text-left border-collapse">
                    <thead>
                        <tr class="bg-red-800 text-amber-200 text-sm">
                            <th class="py-3 px-3 rounded-tl-lg">เลขที่</th>
                            <th class="py-3 px-3">วันที่ยื่น</th>
                            <th class="py-3 px-3">ผู้ยื่นคำร้อง / ชั้น / สาขา</th>
                            <th class="py-3 px-3">ประเภท / รายวิชา / รายละเอียด</th>
                            <th class="py-3 px-3">ไฟล์แนบ</th>
                            <th class="py-3 px-3">สถานะ</th>
                            {ACTION_TH}
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-amber-100 text-sm">
                        {ROWS}
                    </tbody>
                </table>
            </div>
        </div>
"""

@app.get("/login", response_class=HTMLResponse)
def login_page(error: str = ""):
    err_html = ""
    if error == "1":
        err_html = '<div class="bg-red-100 border border-red-400 text-red-900 px-3 py-2 rounded-lg text-xs font-semibold text-center">ชื่อผู้ใช้งานหรือรหัสผ่านไม่ถูกต้อง กรุณาลองใหม่อีกครั้ง</div>'
    elif error == "2":
        err_html = '<div class="bg-amber-100 border border-amber-400 text-amber-900 px-3 py-2 rounded-lg text-xs font-semibold text-center">กรุณาเข้าสู่ระบบก่อนใช้งาน</div>'

    page = LOGIN_TEMPLATE.replace("{COLLEGE_NAME}", html.escape(COLLEGE_NAME))
    page = page.replace("{LOGO_HTML}", get_logo_html())
    page = page.replace("{ERROR_BOX}", err_html)
    return page

@app.post("/login")
def login(role: str = Form(...), username: str = Form(...), password: str = Form(...)):
    username = username.strip()
    authenticated = False

    if role == "admin":
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            authenticated = True
    elif role == "student":
        # ตรวจสอบว่ารหัสนักศึกษาไม่ว่างเปล่า และรหัสผ่านตรงกับค่าที่กำหนด
        if len(username) >= 4 and password == STUDENT_DEFAULT_PASS:
            authenticated = True

    if authenticated:
        token = secrets.token_urlsafe(32)
        ACTIVE_SESSIONS[token] = {"role": role, "user_id": username}
        resp = RedirectResponse(url="/", status_code=303)
        resp.set_cookie(key="session_token", value=token, httponly=True, samesite="lax")
        return resp

    return RedirectResponse(url="/login?error=1", status_code=303)

@app.get("/logout")
def logout(request: Request):
    token = request.cookies.get("session_token")
    if token and token in ACTIVE_SESSIONS:
        del ACTIVE_SESSIONS[token]
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie("session_token")
    return resp

@app.get("/", response_class=HTMLResponse)
def index(request: Request, q: str = "", status: str = "", error: str = "", success: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?error=2", status_code=303)

    is_admin = (user["role"] == "admin")
    user_id = user["user_id"]

    if error == "1":
        alert_box = '<div class="bg-red-100 border border-red-400 text-red-900 px-4 py-3 rounded-lg text-sm font-semibold">คุณไม่มีสิทธิ์เข้าถึงส่วนนี้</div>'
    elif success == "1":
        alert_box = '<div class="bg-emerald-100 border border-emerald-400 text-emerald-900 px-4 py-3 rounded-lg text-sm font-semibold">ส่งคำร้องเข้าระบบเรียบร้อยแล้ว เจ้าหน้าที่จะดำเนินการตรวจสอบข้อมูลของท่านต่อไป</div>'
    else:
        alert_box = ""

    role_label = f"เจ้าหน้าที่ ({html.escape(user_id)})" if is_admin else f"นักศึกษา: {html.escape(user_id)}"
    auth_bar = f"""
    <div class="flex items-center gap-3 bg-red-950/60 border border-amber-400/50 px-4 py-2 rounded-lg">
        <span class="text-xs font-semibold text-amber-300">{role_label}</span>
        <a href="/logout" class="bg-amber-400 hover:bg-amber-500 text-red-950 text-xs font-bold px-3 py-1.5 rounded">ออกจากระบบ</a>
    </div>
    """

    # แสดงฟอร์มยื่นคำร้อง (ล็อกรหัสนักศึกษาอัตโนมัติถ้าเป็นนักศึกษา)
    if is_admin:
        student_form = ""
    else:
        student_form = STUDENT_FORM_TEMPLATE.replace("{LOCKED_STUDENT_ID}", html.escape(user_id)).replace("{READONLY_ATTR}", "readonly")

    # ดึงข้อมูลคำร้องตามสิทธิ์
    conn = sqlite3.connect(DB_NAME)
    query = "SELECT id, created_at, fullname, student_id, class_level, major, subject, topic, detail, status, attachment FROM petitions WHERE 1=1"
    params = []

    if not is_admin:
        # นักศึกษาเห็นเฉพาะคำร้องของรหัสตัวเอง
        query += " AND student_id = ?"
        params.append(user_id)
    else:
        if q.strip():
            query += " AND (fullname LIKE ? OR student_id LIKE ? OR class_level LIKE ? OR major LIKE ? OR subject LIKE ? OR topic LIKE ? OR detail LIKE ?)"
            like_q = f"%{q.strip()}%"
            params.extend([like_q]*7)
        if status.strip():
            query += " AND status = ?"
            params.append(status.strip())

    query += " ORDER BY id DESC"
    items = conn.execute(query, params).fetchall()
    conn.close()

    rows_html = ""
    for item in items:
        pid, created_at, fullname, sid, c_level, major, subject, topic, detail, st, attachment = item
        badge = "bg-amber-100 text-amber-900 border border-amber-300" if st == "รอดำเนินการ" else (
            "bg-emerald-100 text-emerald-800 border border-emerald-300" if st == "อนุมัติแล้ว" else "bg-red-100 text-red-800 border border-red-300"
        )
        file_html = f'<a href="/uploads/{html.escape(attachment)}" target="_blank" class="text-red-700 hover:underline text-xs font-semibold">เปิดดูไฟล์</a>' if attachment else '<span class="text-slate-400 text-xs">-</span>'

        edu_info = f'<br><span class="text-xs text-red-800 font-medium">{html.escape(c_level)} {html.escape(major)}</span>' if (c_level or major) else ""
        subj_info = f'<span class="text-xs font-semibold text-slate-700">วิชา: {html.escape(subject)}</span><br>' if subject else ""

        action_td = ""
        if is_admin:
            action_td = f"""
            <td class="py-3 px-3 text-center space-x-1 whitespace-nowrap">
                <a href="/status/{pid}/อนุมัติแล้ว" class="inline-block bg-emerald-600 text-white text-xs px-2.5 py-1 rounded hover:bg-emerald-700">อนุมัติ</a>
                <a href="/status/{pid}/ไม่อนุมัติ" class="inline-block bg-red-600 text-white text-xs px-2.5 py-1 rounded hover:bg-red-700">ไม่อนุมัติ</a>
                <a href="/delete/{pid}" onclick="return confirm('ยืนยันการลบคำร้องเลขที่ #{pid} ใช่หรือไม่? (ลบแล้วไม่สามารถกู้คืนได้)');" class="inline-block bg-slate-700 text-white text-xs px-2.5 py-1 rounded hover:bg-slate-900">ลบ</a>
            </td>
            """

        rows_html += f"""
        <tr class="hover:bg-amber-50/70">
            <td class="py-3 px-3 font-semibold text-red-900">#{pid}</td>
            <td class="py-3 px-3 text-slate-500 whitespace-nowrap">{html.escape(created_at)}</td>
            <td class="py-3 px-3">{html.escape(fullname)}<br><span class="text-xs text-slate-500">รหัส: {html.escape(sid)}</span>{edu_info}</td>
            <td class="py-3 px-3"><span class="font-semibold text-slate-800">{html.escape(topic)}</span><br>{subj_info}<span class="text-xs text-slate-500">{html.escape(detail)}</span></td>
            <td class="py-3 px-3">{file_html}</td>
            <td class="py-3 px-3 whitespace-nowrap"><span class="px-2.5 py-1 rounded-full text-xs font-semibold {badge}">{html.escape(st)}</span></td>
            {action_td}
        </tr>
        """

    colspan = "7" if is_admin else "6"
    if not rows_html:
        rows_html = f'<tr><td colspan="{colspan}" class="py-6 text-center text-slate-400">ยังไม่มีรายการคำร้องในระบบ</td></tr>'

    if is_admin:
        table_title = "รายการคำร้องทั้งหมดในระบบ (สำหรับเจ้าหน้าที่)"
        export_btn = '<a href="/export" class="bg-amber-400 hover:bg-amber-500 text-red-950 text-sm font-bold px-4 py-2 rounded-lg shadow-sm transition">ดาวน์โหลดรายงาน (.CSV / Excel)</a>'
        action_th = '<th class="py-3 px-3 text-center rounded-tr-lg">จัดการคำร้อง</th>'
        search_bar = f"""
            <form action="/" method="get" class="grid grid-cols-1 md:grid-cols-4 gap-3 bg-amber-50/70 p-3 rounded-lg border border-amber-200">
                <input type="text" name="q" value="{html.escape(q)}" placeholder="ค้นหาชื่อ, รหัส, สาขา, วิชา..."
                    class="md:col-span-2 border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-600">
                <select name="status" class="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-600">
                    <option value="">-- ทุกสถานะ --</option>
                    <option value="รอดำเนินการ" {"selected" if status == "รอดำเนินการ" else ""}>รอดำเนินการ</option>
                    <option value="อนุมัติแล้ว" {"selected" if status == "อนุมัติแล้ว" else ""}>อนุมัติแล้ว</option>
                    <option value="ไม่อนุมัติ" {"selected" if status == "ไม่อนุมัติ" else ""}>ไม่อนุมัติ</option>
                </select>
                <div class="flex gap-2">
                    <button type="submit" class="flex-1 bg-red-800 hover:bg-red-900 text-white text-sm font-semibold px-4 py-2 rounded-lg">ค้นหา</button>
                    <a href="/" class="bg-amber-200 hover:bg-amber-300 text-red-950 text-sm font-semibold px-3 py-2 rounded-lg flex items-center">ล้างค่า</a>
                </div>
            </form>
        """
    else:
        table_title = "ประวัติการยื่นคำร้องและสถานะของคุณ"
        export_btn = ""
        action_th = ""
        search_bar = ""

    list_section = LIST_SECTION_TEMPLATE.replace("{TABLE_TITLE}", table_title)
    list_section = list_section.replace("{EXPORT_BTN}", export_btn)
    list_section = list_section.replace("{SEARCH_BAR}", search_bar)
    list_section = list_section.replace("{ACTION_TH}", action_th)
    list_section = list_section.replace("{ROWS}", rows_html)

    page = HTML_TEMPLATE.replace("{COLLEGE_NAME}", html.escape(COLLEGE_NAME)).replace("{LOGO_HTML}", get_logo_html())
    page = page.replace("{AUTH_BAR}", auth_bar).replace("{ALERT_BOX}", alert_box)
    page = page.replace("{STUDENT_FORM_SECTION}", student_form).replace("{LIST_SECTION}", list_section)
    return page

@app.post("/submit")
def submit(
    request: Request,
    fullname: str = Form(...),
    student_id: str = Form(...),
    class_level: str = Form(""),
    major: str = Form(""),
    subject: str = Form(""),
    topic: str = Form(...),
    detail: str = Form(...),
    file: UploadFile = File(None)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?error=2", status_code=303)

    # ป้องกันนักศึกษาแอบแก้รหัสนักศึกษาเป็นของคนอื่น
    actual_student_id = user["user_id"] if user["role"] == "student" else student_id

    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    saved_filename = ""
    if file and file.filename:
        safe_name = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{os.path.basename(file.filename)}"
        file_path = os.path.join(UPLOAD_DIR, safe_name)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        saved_filename = safe_name

    conn = sqlite3.connect(DB_NAME)
    conn.execute(
        "INSERT INTO petitions (fullname, student_id, class_level, major, subject, topic, detail, attachment, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (fullname, actual_student_id, class_level, major, subject, topic, detail, saved_filename, now)
    )
    conn.commit()
    conn.close()
    return RedirectResponse(url="/?success=1", status_code=303)

@app.get("/status/{pid}/{new_status}")
def update_status(request: Request, pid: int, new_status: str):
    user = get_current_user(request)
    if not user or user["role"] != "admin":
        return RedirectResponse(url="/?error=1", status_code=303)
    conn = sqlite3.connect(DB_NAME)
    conn.execute("UPDATE petitions SET status = ? WHERE id = ?", (new_status, pid))
    conn.commit()
    conn.close()
    return RedirectResponse(url="/", status_code=303)

@app.get("/delete/{pid}")
def delete_petition(request: Request, pid: int):
    user = get_current_user(request)
    if not user or user["role"] != "admin":
        return RedirectResponse(url="/?error=1", status_code=303)
    conn = sqlite3.connect(DB_NAME)
    row = conn.execute("SELECT attachment FROM petitions WHERE id = ?", (pid,)).fetchone()
    if row and row[0]:
        file_path = os.path.join(UPLOAD_DIR, row[0])
        if os.path.exists(file_path):
            os.remove(file_path)
    conn.execute("DELETE FROM petitions WHERE id = ?", (pid,))
    conn.commit()
    conn.close()
    return RedirectResponse(url="/", status_code=303)

@app.get("/export")
def export_csv(request: Request):
    user = get_current_user(request)
    if not user or user["role"] != "admin":
        return RedirectResponse(url="/?error=1", status_code=303)
    conn = sqlite3.connect(DB_NAME)
    rows = conn.execute("SELECT id, created_at, fullname, student_id, class_level, major, subject, topic, detail, status, attachment FROM petitions ORDER BY id DESC").fetchall()
    conn.close()

    output = io.StringIO()
    output.write('\ufeff')
    writer = csv.writer(output)
    writer.writerow(["เลขที่คำร้อง", "วันที่ยื่น", "ชื่อ-นามสกุล", "รหัสประจำตัว", "ระดับชั้น", "สาขาวิชา", "รายวิชา", "ประเภทคำร้อง", "รายละเอียด", "สถานะ", "ไฟล์แนบ"])
    for r in rows:
        writer.writerow(r)

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=petitions_report.csv"}
    )