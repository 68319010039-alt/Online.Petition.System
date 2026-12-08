from fastapi import FastAPI, Form, UploadFile, File, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
import sqlite3, os, shutil, csv, io, html
from datetime import datetime

app = FastAPI()
DB_NAME = "petitions.db"
UPLOAD_DIR = "uploads"
STATIC_DIR = "static"
ADMIN_PASSWORD = "admin1234"
COLLEGE_NAME = "วิทยาลัยเทคนิคสว่างแดนดิน"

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

def is_admin(request: Request) -> bool:
    return request.cookies.get("admin_session") == "authenticated"

def get_logo_html() -> str:
    for fname in sorted(os.listdir(STATIC_DIR)):
        if fname.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".jfif")):
            ts = int(os.path.getmtime(os.path.join(STATIC_DIR, fname)))
            return f'<img src="/static/{fname}?v={ts}" alt="ตราวิทยาลัยเทคนิคสว่างแดนดิน" class="w-16 h-16 md:w-20 md:h-20 object-contain rounded-full bg-white p-1 shadow-md border-2 border-amber-400 shrink-0">'
    return ""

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
                        <input type="text" name="student_id" required placeholder="เช่น 6720101001"
                            class="w-full border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-red-600 focus:border-red-600">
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

        {ADMIN_SECTION}
    </div>
</body>
</html>
"""

ADMIN_SECTION_TEMPLATE = """
        <div class="bg-white p-6 rounded-xl shadow-sm border-t-4 border-amber-400 border-x border-b border-amber-200 space-y-4">
            <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-3 border-b border-amber-200 pb-3">
                <h2 class="text-lg font-bold text-red-900">รายการคำร้องทั้งหมดในระบบ (สำหรับเจ้าหน้าที่)</h2>
                <a href="/export" class="bg-amber-400 hover:bg-amber-500 text-red-950 text-sm font-bold px-4 py-2 rounded-lg shadow-sm transition">
                    ดาวน์โหลดรายงาน (.CSV / Excel)
                </a>
            </div>

            <form action="/" method="get" class="grid grid-cols-1 md:grid-cols-4 gap-3 bg-amber-50/70 p-3 rounded-lg border border-amber-200">
                <input type="text" name="q" value="{SEARCH_Q}" placeholder="ค้นหาชื่อ, รหัส, สาขา, วิชา..."
                    class="md:col-span-2 border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-600">
                <select name="status" class="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-600">
                    <option value="">-- ทุกสถานะ --</option>
                    <option value="รอดำเนินการ" {SEL_PENDING}>รอดำเนินการ</option>
                    <option value="อนุมัติแล้ว" {SEL_APPROVED}>อนุมัติแล้ว</option>
                    <option value="ไม่อนุมัติ" {SEL_REJECTED}>ไม่อนุมัติ</option>
                </select>
                <div class="flex gap-2">
                    <button type="submit" class="flex-1 bg-red-800 hover:bg-red-900 text-white text-sm font-semibold px-4 py-2 rounded-lg">ค้นหา</button>
                    <a href="/" class="bg-amber-200 hover:bg-amber-300 text-red-950 text-sm font-semibold px-3 py-2 rounded-lg flex items-center">ล้างค่า</a>
                </div>
            </form>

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
                            <th class="py-3 px-3 text-center rounded-tr-lg">จัดการคำร้อง</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-amber-100 text-sm">
                        {ROWS}
                    </tbody>
                </table>
            </div>
        </div>
"""

@app.get("/", response_class=HTMLResponse)
def index(request: Request, q: str = "", status: str = "", error: str = "", success: str = ""):
    admin = is_admin(request)

    if error == "1":
        alert_box = '<div class="bg-red-100 border border-red-400 text-red-900 px-4 py-3 rounded-lg text-sm font-semibold">รหัสผ่านเจ้าหน้าที่ไม่ถูกต้อง หรือคุณไม่มีสิทธิ์เข้าถึงส่วนนี้</div>'
    elif success == "1":
        alert_box = '<div class="bg-emerald-100 border border-emerald-400 text-emerald-900 px-4 py-3 rounded-lg text-sm font-semibold">ส่งคำร้องเข้าระบบเรียบร้อยแล้ว เจ้าหน้าที่จะดำเนินการตรวจสอบข้อมูลของท่านต่อไป</div>'
    else:
        alert_box = ""

    if admin:
        auth_bar = """
        <div class="flex items-center gap-3 bg-red-950/60 border border-amber-400/50 px-4 py-2 rounded-lg">
            <span class="text-xs font-semibold text-amber-300">สถานะ: เจ้าหน้าที่ (Admin)</span>
            <a href="/logout" class="bg-amber-400 hover:bg-amber-500 text-red-950 text-xs font-bold px-3 py-1.5 rounded">ออกจากระบบ</a>
        </div>
        """

        conn = sqlite3.connect(DB_NAME)
        query = "SELECT id, created_at, fullname, student_id, class_level, major, subject, topic, detail, status, attachment FROM petitions WHERE 1=1"
        params = []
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

            rows_html += f"""
            <tr class="hover:bg-amber-50/70">
                <td class="py-3 px-3 font-semibold text-red-900">#{pid}</td>
                <td class="py-3 px-3 text-slate-500 whitespace-nowrap">{html.escape(created_at)}</td>
                <td class="py-3 px-3">{html.escape(fullname)}<br><span class="text-xs text-slate-500">รหัส: {html.escape(sid)}</span>{edu_info}</td>
                <td class="py-3 px-3"><span class="font-semibold text-slate-800">{html.escape(topic)}</span><br>{subj_info}<span class="text-xs text-slate-500">{html.escape(detail)}</span></td>
                <td class="py-3 px-3">{file_html}</td>
                <td class="py-3 px-3 whitespace-nowrap"><span class="px-2.5 py-1 rounded-full text-xs font-semibold {badge}">{html.escape(st)}</span></td>
                <td class="py-3 px-3 text-center space-x-1 whitespace-nowrap">
                    <a href="/status/{pid}/อนุมัติแล้ว" class="inline-block bg-emerald-600 text-white text-xs px-2.5 py-1 rounded hover:bg-emerald-700">อนุมัติ</a>
                    <a href="/status/{pid}/ไม่อนุมัติ" class="inline-block bg-red-600 text-white text-xs px-2.5 py-1 rounded hover:bg-red-700">ไม่อนุมัติ</a>
                    <a href="/delete/{pid}" onclick="return confirm('ยืนยันการลบคำร้องเลขที่ #{pid} ใช่หรือไม่? (ลบแล้วไม่สามารถกู้คืนได้)');" class="inline-block bg-slate-700 text-white text-xs px-2.5 py-1 rounded hover:bg-slate-900">ลบ</a>
                </td>
            </tr>
            """

        if not rows_html:
            rows_html = '<tr><td colspan="7" class="py-6 text-center text-slate-400">ไม่พบรายการคำร้องที่ตรงกับเงื่อนไข</td></tr>'

        admin_section = ADMIN_SECTION_TEMPLATE.replace("{SEARCH_Q}", html.escape(q))
        admin_section = admin_section.replace("{SEL_PENDING}", "selected" if status == "รอดำเนินการ" else "")
        admin_section = admin_section.replace("{SEL_APPROVED}", "selected" if status == "อนุมัติแล้ว" else "")
        admin_section = admin_section.replace("{SEL_REJECTED}", "selected" if status == "ไม่อนุมัติ" else "")
        admin_section = admin_section.replace("{ROWS}", rows_html)
    else:
        auth_bar = """
        <form action="/login" method="post" class="flex items-center gap-2">
            <input type="password" name="password" placeholder="รหัสผ่านเจ้าหน้าที่" required
                class="text-slate-800 text-xs rounded-lg px-3 py-2 w-40 focus:outline-none">
            <button type="submit" class="bg-amber-400 hover:bg-amber-500 text-red-950 text-xs font-bold px-3 py-2 rounded-lg shadow">เข้าสู่ระบบเจ้าหน้าที่</button>
        </form>
        """
        admin_section = ""

    page = HTML_TEMPLATE.replace("{COLLEGE_NAME}", html.escape(COLLEGE_NAME)).replace("{LOGO_HTML}", get_logo_html())
    page = page.replace("{AUTH_BAR}", auth_bar).replace("{ALERT_BOX}", alert_box)
    page = page.replace("{ADMIN_SECTION}", admin_section)
    return page

@app.post("/login")
def login(password: str = Form(...)):
    if password == ADMIN_PASSWORD:
        resp = RedirectResponse(url="/", status_code=303)
        resp.set_cookie(key="admin_session", value="authenticated", httponly=True)
        return resp
    return RedirectResponse(url="/?error=1", status_code=303)

@app.get("/logout")
def logout():
    resp = RedirectResponse(url="/", status_code=303)
    resp.delete_cookie("admin_session")
    return resp

@app.post("/submit")
def submit(
    fullname: str = Form(...),
    student_id: str = Form(...),
    class_level: str = Form(""),
    major: str = Form(""),
    subject: str = Form(""),
    topic: str = Form(...),
    detail: str = Form(...),
    file: UploadFile = File(None)
):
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
        (fullname, student_id, class_level, major, subject, topic, detail, saved_filename, now)
    )
    conn.commit()
    conn.close()
    return RedirectResponse(url="/?success=1", status_code=303)

@app.get("/status/{pid}/{new_status}")
def update_status(request: Request, pid: int, new_status: str):
    if not is_admin(request):
        return RedirectResponse(url="/?error=1", status_code=303)
    conn = sqlite3.connect(DB_NAME)
    conn.execute("UPDATE petitions SET status = ? WHERE id = ?", (new_status, pid))
    conn.commit()
    conn.close()
    return RedirectResponse(url="/", status_code=303)

@app.get("/delete/{pid}")
def delete_petition(request: Request, pid: int):
    if not is_admin(request):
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
    if not is_admin(request):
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
