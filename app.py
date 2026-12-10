import streamlit as st
from groq import Groq
import pandas as pd
from PIL import Image
import io, base64, json, psycopg2, hashlib, os, re
from datetime import datetime
from zoneinfo import ZoneInfo

st.set_page_config(page_title="AI Brain Teachers — CBC/CBE, Broadsheet & School ERP", page_icon="🏫", layout="wide")

st.markdown("""
<style>
[data-testid="stAppViewContainer"], .stApp {
    background: radial-gradient(circle at top right, #1E3A8A 0%, #0F172A 48%, #050811 100%) !important;
}
[data-testid="stHeader"] { background: rgba(0,0,0,0) !important; }
[data-testid="stMainBlockContainer"] {
    background: rgba(15, 23, 42, 0.92);
    border-radius: 20px;
    padding: 1.8rem;
    margin-top: 1rem;
    border: 1px solid rgba(56, 189, 248, 0.55);
}
h1, h2, h3, label, p, li, td, th { color: #F8FAFC !important; }
h1, h2 {
    background: linear-gradient(90deg, #38BDF8, #34D399, #FBBF24);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    font-weight: 800 !important;
}
[data-testid="stAlert"] p, [data-testid="stAlert"] span, [data-testid="stAlert"] div { color: #0F172A !important; font-weight: 600 !important; }
input, textarea, select { background-color: #FFFFFF !important; color: #000000 !important; -webkit-text-fill-color: #000000 !important; font-weight: 600 !important; }
div.stButton > button {
    background: linear-gradient(135deg, #2563EB 0%, #059669 55%, #0284C7 100%);
    color: #FFFFFF !important;
    border: 1px solid rgba(255, 255, 255, 0.35);
    border-radius: 14px;
    font-weight: 700;
}
.school-banner {
    background: rgba(30, 58, 138, 0.85);
    border: 1px solid #38BDF8;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 14px;
}
</style>
""", unsafe_allow_html=True)

client = Groq(api_key=st.secrets["GROQ_API_KEY"])

COUNTRY_TZ = {
    "🇰🇪 Kenya — CBC / CBE (Grade 1–12) & 8-4-4 (Form 3–4 hadi 2027)": "Africa/Nairobi",
    "🇺🇬 Uganda — NCDC Lower & Upper Secondary": "Africa/Kampala",
    "🇹🇿 Tanzania — NECTA (Standard 1–7, Form 1–6)": "Africa/Dar_es_Salaam",
    "🇳🇬 Nigeria — NERDC / WAEC / NECO": "Africa/Lagos",
    "🇿🇦 South Africa — CAPS / NSC Matric": "Africa/Johannesburg",
    "🇬🇧 UK — National Curriculum / GCSE / A-Level": "Europe/London",
    "🇺🇸 USA — K-12 / Common Core / GPA": "America/New_York",
    "🇮🇳 India — CBSE / ICSE": "Asia/Kolkata",
    "🇨🇳 China — Gaokao / K-12": "Asia/Shanghai",
    "🇨🇦 Canada — Provincial K-12 / Post-Secondary": "America/Toronto",
    "🎓 TVET / Technical College & University (Global)": "Africa/Nairobi"
}

def local_now():
    return datetime.now(ZoneInfo(st.session_state.get("active_tz", "Africa/Nairobi")))

def process_img(uploaded_file, size=(650, 650)):
    if uploaded_file is None:
        return ""
    uploaded_file.seek(0)
    img = Image.open(uploaded_file).convert("RGB")
    img.thumbnail(size)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=75)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def hash_val(val):
    return hashlib.sha256(val.strip().encode("utf-8")).hexdigest()

def calc_grade_rubric(mean_score, curriculum_str):
    if mean_score is None:
        return "-"
    s = float(mean_score)
    if "CBC" in curriculum_str or "Kenya" in curriculum_str:
        if "Form 3" in curriculum_str or "Form 4" in curriculum_str:
            if s >= 80: return "A (12 pts)"
            elif s >= 75: return "A- (11 pts)"
            elif s >= 70: return "B+ (10 pts)"
            elif s >= 65: return "B (9 pts)"
            elif s >= 60: return "B- (8 pts)"
            elif s >= 55: return "C+ (7 pts)"
            elif s >= 50: return "C (6 pts)"
            elif s >= 45: return "C- (5 pts)"
            elif s >= 40: return "D+ (4 pts)"
            elif s >= 35: return "D (3 pts)"
            elif s >= 30: return "D- (2 pts)"
            else: return "E (1 pt)"
        else:
            if s >= 90: return "EE1 (Exceeding Exp - 8 pts)"
            elif s >= 75: return "EE2 (Exceeding Exp - 7 pts)"
            elif s >= 58: return "ME1 (Meeting Exp - 6 pts)"
            elif s >= 41: return "ME2 (Meeting Exp - 5 pts)"
            elif s >= 31: return "AE1 (Approaching Exp - 4 pts)"
            elif s >= 21: return "AE2 (Approaching Exp - 3 pts)"
            elif s >= 11: return "BE1 (Below Exp - 2 pts)"
            else: return "BE2 (Below Exp - 1 pt)"
    elif "TVET" in curriculum_str or "University" in curriculum_str:
        if s >= 70: return "A — First Class / Distinction"
        elif s >= 60: return "B — Second Upper / Credit"
        elif s >= 50: return "C — Second Lower / Pass"
        elif s >= 40: return "D — Pass"
        else: return "E — Fail / Supplementary"
    else:
        if s >= 80: return "A / Distinction"
        elif s >= 70: return "B / Merit"
        elif s >= 60: return "C / Credit"
        elif s >= 50: return "D / Pass"
        else: return "F / Below Pass"

def get_db():
    return psycopg2.connect(st.secrets["DATABASE_URL"])
def ensure_tables():
    conn = get_db()
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS schools_registry (school_code TEXT PRIMARY KEY, school_name TEXT, principal_name TEXT, principal_login_id TEXT, secret_key_hash TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS school_staff (login_id TEXT PRIMARY KEY, full_name TEXT, school_code TEXT, school_name TEXT, role_title TEXT, assigned_class TEXT, assigned_subject TEXT, password_hash TEXT, pin_hash TEXT, avatar_b64 TEXT, is_principal INTEGER DEFAULT 0, is_active INTEGER DEFAULT 1)")
    c.execute("CREATE TABLE IF NOT EXISTS exam_marks (id SERIAL PRIMARY KEY, school_code TEXT, exam_year TEXT, term_name TEXT, class_level TEXT, adm_no TEXT, student_name TEXT, subject_name TEXT, score DOUBLE PRECISION, max_score DOUBLE PRECISION DEFAULT 100, teacher_feedback TEXT, marked_by TEXT, marked_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS fee_structures (id SERIAL PRIMARY KEY, school_code TEXT, exam_year TEXT, term_name TEXT, class_level TEXT, tuition_fee DOUBLE PRECISION DEFAULT 0, boarding_or_lunch DOUBLE PRECISION DEFAULT 0, activity_and_exam DOUBLE PRECISION DEFAULT 0, total_required DOUBLE PRECISION DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS student_fees (id SERIAL PRIMARY KEY, school_code TEXT, exam_year TEXT, term_name TEXT, class_level TEXT, adm_no TEXT, student_name TEXT, total_fee DOUBLE PRECISION DEFAULT 0, amount_paid DOUBLE PRECISION DEFAULT 0, balance_due DOUBLE PRECISION DEFAULT 0, payment_mode TEXT, last_updated TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS teacher_work_logs (id SERIAL PRIMARY KEY, school_code TEXT, log_date TEXT, log_time TEXT, teacher_name TEXT, role_title TEXT, class_level TEXT, activity_type TEXT, details TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS school_visitors (id SERIAL PRIMARY KEY, school_code TEXT, visit_date TEXT, time_in TEXT, time_out TEXT, visitor_name TEXT, id_or_phone TEXT, purpose TEXT, person_visited TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS school_master_archive (id SERIAL PRIMARY KEY, school_code TEXT, school_name TEXT, rec_date TEXT, rec_time TEXT, category TEXT, subject_name TEXT, details TEXT, amount_or_qty TEXT, recorded_by TEXT)")
    conn.commit()
    conn.close()
ensure_tables()
def register_school_principal(s_code, s_name, p_name, lid, pw, pin, secret_key, av):
    conn = get_db()
    c = conn.cursor()
    sc = s_code.upper().strip()
    try:
        c.execute("INSERT INTO schools_registry VALUES (%s, %s, %s, %s, %s)", (sc, s_name.strip(), p_name.strip(), lid.lower().strip(), hash_val(secret_key)))
        c.execute("INSERT INTO school_staff VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, 1)", (lid.lower().strip(), p_name.strip(), sc, s_name.strip(), "Principal / Head of Institution", "All Classes", "All Subjects", hash_val(pw), hash_val(pin), av))
        conn.commit()
        conn.close()
        return True, "Shule imesajiliwa na kufungwa kwa siri ya Mkuu wa Shule!"
    except psycopg2.IntegrityError:
        conn.rollback()
        conn.close()
        return False, "School Code au Email/Simu tayari imesajiliwa."

def register_school_teacher(s_code, secret_key, fname, role, a_class, a_subj, lid, pw, pin, av):
    conn = get_db()
    c = conn.cursor()
    sc = s_code.upper().strip()
    c.execute("SELECT school_name FROM schools_registry WHERE school_code=%s AND secret_key_hash=%s", (sc, hash_val(secret_key)))
    sch = c.fetchone()
    if not sch:
        conn.close()
        return False, "School Code au Neno la Siri la Mkuu wa Shule si sahihi. Ruhusa imekataliwa!"
    try:
        c.execute("INSERT INTO school_staff VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, 1)", (lid.lower().strip(), fname.strip(), sc, sch[0], role.strip(), a_class.strip(), a_subj.strip(), hash_val(pw), hash_val(pin), av))
        conn.commit()
        conn.close()
        return True, f"Umeunganishwa na {sch[0]}!"
    except psycopg2.IntegrityError:
        conn.rollback()
        conn.close()
        return False, "Email au Simu tayari imesajiliwa."

def login_school_user(lid, s_code, pw):
    conn = get_db()
    c = conn.cursor()
    sc = s_code.upper().strip()
    c.execute("SELECT st.full_name, sr.school_name, st.role_title, st.assigned_class, st.assigned_subject, st.avatar_b64, st.is_principal, st.is_active, st.school_code FROM school_staff st JOIN schools_registry sr ON st.school_code = sr.school_code WHERE st.login_id=%s AND st.school_code=%s AND st.password_hash=%s", (lid.lower().strip(), sc, hash_val(pw)))
    row = c.fetchone()
    conn.close()
    return row

def reset_school_pw(lid, s_code, pin, new_pw):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT login_id FROM school_staff WHERE login_id=%s AND school_code=%s AND pin_hash=%s", (lid.lower().strip(), s_code.upper().strip(), hash_val(pin)))
    if c.fetchone():
        c.execute("UPDATE school_staff SET password_hash=%s WHERE login_id=%s", (hash_val(new_pw), lid.lower().strip()))
        conn.commit()
        conn.close()
        return True
    conn.close()
    return False

def get_school_teachers(sc):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT login_id, full_name, role_title, assigned_class, assigned_subject, is_principal, is_active FROM school_staff WHERE school_code=%s", (sc,))
    rows = c.fetchall()
    conn.close()
    return rows

def toggle_teacher_access(target_lid, sc, active_flag):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE school_staff SET is_active=%s WHERE login_id=%s AND school_code=%s AND is_principal=0", (active_flag, target_lid, sc))
    conn.commit()
    conn.close()

def upsert_exam_mark(sc, yr, trm, cls, adm, sname, subj, score, max_sc, fb, m_by):
    conn = get_db()
    c = conn.cursor()
    now_str = local_now().strftime("%Y-%m-%d %H:%M")
    c.execute("SELECT id FROM exam_marks WHERE school_code=%s AND exam_year=%s AND term_name=%s AND class_level=%s AND adm_no=%s AND subject_name=%s", (sc, yr, trm, cls, adm.strip(), subj.strip()))
    existing = c.fetchone()
    if existing:
        c.execute("UPDATE exam_marks SET student_name=%s, score=%s, max_score=%s, teacher_feedback=%s, marked_by=%s, marked_at=%s WHERE id=%s", (sname.strip(), float(score), float(max_sc), fb, m_by, now_str, existing[0]))
    else:
        c.execute("INSERT INTO exam_marks (school_code, exam_year, term_name, class_level, adm_no, student_name, subject_name, score, max_score, teacher_feedback, marked_by, marked_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", (sc, yr, trm, cls, adm.strip(), sname.strip(), subj.strip(), float(score), float(max_sc), fb, m_by, now_str))
    conn.commit()
    conn.close()

def get_exam_marks(sc):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, exam_year, term_name, class_level, adm_no, student_name, subject_name, score, max_score, teacher_feedback, marked_by, marked_at FROM exam_marks WHERE school_code=%s ORDER BY id ASC", (sc,))
    rows = c.fetchall()
    conn.close()
    return rows

def save_fee_structure(sc, yr, trm, cls, tuit, board, act):
    tot = float(tuit) + float(board) + float(act)
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id FROM fee_structures WHERE school_code=%s AND exam_year=%s AND term_name=%s AND class_level=%s", (sc, yr, trm, cls))
    ex = c.fetchone()
    if ex:
        c.execute("UPDATE fee_structures SET tuition_fee=%s, boarding_or_lunch=%s, activity_and_exam=%s, total_required=%s WHERE id=%s", (float(tuit), float(board), float(act), tot, ex[0]))
    else:
        c.execute("INSERT INTO fee_structures (school_code, exam_year, term_name, class_level, tuition_fee, boarding_or_lunch, activity_and_exam, total_required) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", (sc, yr, trm, cls, float(tuit), float(board), float(act), tot))
    conn.commit()
    conn.close()

def get_fee_structures(sc):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, exam_year, term_name, class_level, tuition_fee, boarding_or_lunch, activity_and_exam, total_required FROM fee_structures WHERE school_code=%s ORDER BY class_level ASC, term_name ASC", (sc,))
    rows = c.fetchall()
    conn.close()
    return rows

def record_student_fee(sc, yr, trm, cls, adm, sname, tot_fee, paid_now, pmode):
    conn = get_db()
    c = conn.cursor()
    now_str = local_now().strftime("%Y-%m-%d %H:%M")
    c.execute("SELECT id, amount_paid FROM student_fees WHERE school_code=%s AND exam_year=%s AND term_name=%s AND class_level=%s AND adm_no=%s", (sc, yr, trm, cls, adm.strip()))
    ex = c.fetchone()
    if ex:
        new_paid = float(ex[1]) + float(paid_now)
        new_bal = max(0.0, float(tot_fee) - new_paid)
        c.execute("UPDATE student_fees SET student_name=%s, total_fee=%s, amount_paid=%s, balance_due=%s, payment_mode=%s, last_updated=%s WHERE id=%s", (sname.strip(), float(tot_fee), new_paid, new_bal, pmode, now_str, ex[0]))
    else:
        bal = max(0.0, float(tot_fee) - float(paid_now))
        c.execute("INSERT INTO student_fees (school_code, exam_year, term_name, class_level, adm_no, student_name, total_fee, amount_paid, balance_due, payment_mode, last_updated) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", (sc, yr, trm, cls, adm.strip(), sname.strip(), float(tot_fee), float(paid_now), bal, pmode, now_str))
    conn.commit()
    conn.close()

def get_student_fees(sc):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, exam_year, term_name, class_level, adm_no, student_name, total_fee, amount_paid, balance_due, payment_mode, last_updated FROM student_fees WHERE school_code=%s ORDER BY class_level ASC, term_name ASC, id ASC", (sc,))
    rows = c.fetchall()
    conn.close()
    return rows

def add_teacher_work_log(sc, tname, role, cls, act_type, details):
    conn = get_db()
    c = conn.cursor()
    now_dt = local_now()
    c.execute("INSERT INTO teacher_work_logs (school_code, log_date, log_time, teacher_name, role_title, class_level, activity_type, details) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", (sc, now_dt.strftime("%Y-%m-%d"), now_dt.strftime("%H:%M:%S"), tname, role, cls, act_type, details.strip()))
    conn.commit()
    conn.close()

def get_teacher_work_logs(sc):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, log_date, log_time, teacher_name, role_title, class_level, activity_type, details FROM teacher_work_logs WHERE school_code=%s ORDER BY id DESC", (sc,))
    rows = c.fetchall()
    conn.close()
    return rows

def add_school_visitor(sc, vname, vid, purp, host):
    conn = get_db()
    c = conn.cursor()
    now_dt = local_now()
    c.execute("INSERT INTO school_visitors (school_code, visit_date, time_in, time_out, visitor_name, id_or_phone, purpose, person_visited) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", (sc, now_dt.strftime("%Y-%m-%d"), now_dt.strftime("%H:%M:%S"), "Ndani ya Shule", vname.strip(), vid.strip(), purp.strip(), host.strip()))
    conn.commit()
    conn.close()

def signout_school_visitor(vid, sc):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE school_visitors SET time_out=%s WHERE id=%s AND school_code=%s", (local_now().strftime("%H:%M:%S"), vid, sc))
    conn.commit()
    conn.close()

def get_school_visitors(sc):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, visit_date, time_in, time_out, visitor_name, id_or_phone, purpose, person_visited FROM school_visitors WHERE school_code=%s ORDER BY id ASC", (sc,))
    rows = c.fetchall()
    conn.close()
    return rows

def add_school_archive(sc, sname, cat, subj, det, qty, rec_by):
    conn = get_db()
    c = conn.cursor()
    now_dt = local_now()
    c.execute("INSERT INTO school_master_archive (school_code, school_name, rec_date, rec_time, category, subject_name, details, amount_or_qty, recorded_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", (sc, sname, now_dt.strftime("%Y-%m-%d"), now_dt.strftime("%H:%M:%S"), cat, subj.strip(), det.strip(), str(qty).strip(), rec_by))
    conn.commit()
    conn.close()

def get_school_archive(sc):
    conn = get_db()
    c = conn.cursor()
if "sch_logged_in" not in st.session_state:
    st.session_state.sch_logged_in = False

if not st.session_state.sch_logged_in:
    st.title("🏫 AI Brain Teachers — CBC/CBE, Exam Broadsheet & School Management")
    st.caption("Kenya CBC/CBE (Grade 1–12), 8-4-4 Transition (hadi 2027), TVET/University & Global Curricula")
    t_in, t_prn, t_tch, t_fp = st.tabs([
        "🔑 Ingia (School Login)",
        "🏛️ Sajili Shule (Principal / Owner Only)",
        "👩‍🏫 Sajili Mwalimu (Kwa Siri ya Principal)",
        "🔄 Forgot Password"
    ])

    with t_in:
        l_sc = st.text_input("🏛️ Namba ya Shule (School Code):", key="sl_sc")
        l_id = st.text_input("📧 Email au Simu:", key="sl_id")
        l_pw = st.text_input("🔒 Password:", type="password", key="sl_pw")
        if st.button("🚀 Ingia Kwenye Mfumo wa Shule", use_container_width=True):
            u = login_school_user(l_id, l_sc, l_pw)
            if u:
                if u[7] == 0:
                    st.error("🚫 Akaunti yako imefungiwa na Mkuu wa Shule (Principal).")
                else:
                    st.session_state.sch_logged_in = True
                    st.session_state.s_email = l_id.lower().strip()
                    st.session_state.s_full_name = u[0]
                    st.session_state.s_school_name = u[1]
                    st.session_state.s_role = u[2]
                    st.session_state.s_assigned_class = u[3]
                    st.session_state.s_assigned_subject = u[4]
                    st.session_state.s_avatar = u[5]
                    st.session_state.s_is_principal = (u[6] == 1)
                    st.session_state.s_school_code = u[8]
                    st.rerun()
            else:
                st.error("❌ School Code, Email/Simu, au Password si sahihi.")

    with t_prn:
        st.warning("🛡️ Sehemu hii ni ya Mkuu wa Shule (Principal / Director / Dean) pekee.")
        p_sname = st.text_input("🏫 Jina Rasmi la Shule / Chuo:")
        p_scode = st.text_input("🆔 Tengeneza Namba ya Shule (School Code):")
        p_sec = st.text_input("🔐 Tengeneza Neno la Siri la Mkuu wa Shule (Principal Secret Key):", type="password")
        p_name = st.text_input("👤 Jina Kamili la Mkuu wa Shule (Principal):")
        p_id = st.text_input("📧 Email au Simu ya Principal:")
        p_pw = st.text_input("🔒 Password ya Kuingia:", type="password")
        p_pin = st.text_input("🛡️ Recovery PIN (4-6 digits):", max_chars=6, key="p_pin")
        p_av = st.file_uploader("📸 Optional: Nembo ya Shule / Picha:", type=["jpg", "jpeg", "png", "webp"], key="p_av")
        if st.button("✅ Sajili Shule & Funga Mfumo kwa Siri ya Principal", use_container_width=True):
            if p_sname and p_scode and len(p_sec) >= 4 and p_name and p_id and len(p_pw) >= 4 and len(p_pin) >= 4:
                ok, msg = register_school_principal(p_scode, p_sname, p_name, p_id, p_pw, p_pin, p_sec, process_img(p_av, (220, 220)))
                if ok:
                    st.success(f"🎉 {msg}")
                else:
                    st.error(f"⚠️ {msg}")
            else:
                st.warning("⚠️ Jaza sehemu zote muhimu.")

    with t_tch:
        st.info("🔒 Lazima uwe na School Code na Neno la Siri ulilopewa na Mkuu wa Shule (Principal).")
        tc_sc = st.text_input("🏛️ Namba ya Shule (School Code):")
        tc_sec = st.text_input("🔐 Neno la Siri la Principal (Secret Key):", type="password")
        tc_nm = st.text_input("👩‍🏫 Jina Kamili la Mwalimu:")
        tc_rl = st.selectbox("🎓 Wadhifa Shuleni:", [
            "Subject Teacher (Mwalimu wa Somo)",
            "Class Teacher (Mwalimu wa Darasa)",
            "Head of Department (HOD) / Senior Teacher",
            "Deputy Principal (Naibu Mkuu wa Shule)",
            "School Bursar / Accountant (Mhasibu)",
            "University / TVET Lecturer"
        ])
        tc_cls = st.text_input("📚 Darasa Unalofundisha / Kusimamia:")
        tc_sub = st.text_input("📖 Somo Lako (Subject):")
        tc_id = st.text_input("📧 Email au Simu Yako:")
        tc_pw = st.text_input("🔒 Weka Password Yako:", type="password")
        tc_pn = st.text_input("🛡️ Recovery PIN (4-6 digits):", max_chars=6, key="tc_pn")
        tc_av = st.file_uploader("📸 Optional: Picha Yako:", type=["jpg", "jpeg", "png", "webp"], key="tc_av")
        if st.button("✅ Jiunge na Shule", use_container_width=True):
            if tc_sc and tc_sec and tc_nm and tc_id and len(tc_pw) >= 4 and len(tc_pn) >= 4:
                ok, msg = register_school_teacher(tc_sc, tc_sec, tc_nm, tc_rl, tc_cls or "General", tc_sub or "General", tc_id, tc_pw, tc_pn, process_img(tc_av, (220, 220)))
                if ok:
                    st.success(f"🎉 {msg}")
                else:
                    st.error(f"🚫 {msg}")
            else:
                st.warning("⚠️ Jaza sehemu zote muhimu.")

    with t_fp:
        f_sc = st.text_input("🏛️ School Code:", key="sf_sc")
        f_id = st.text_input("📧 Email au Simu:", key="sf_id")
        f_pn = st.text_input("🛡️ Recovery PIN:", type="password", key="sf_pn")
        f_np = st.text_input("🔑 Password Mpya:", type="password", key="sf_np")
        if st.button("🔄 Badilisha Password", use_container_width=True):
            if f_sc and f_id and f_pn and len(f_np) >= 4 and reset_school_pw(f_id, f_sc, f_pn, f_np):
                st.success("✅ Password imebadilishwa!")
            else:
                st.error("❌ Taarifa si sahihi.")
    st.stop()

top1, top2, top3 = st.columns([1, 5, 1.3])
with top1:
    if st.session_state.get("s_avatar"):
        st.image(base64.b64decode(st.session_state.s_avatar), width=80)
    else:
        st.markdown("### 🏫")
with top2:
    st.markdown(f"""
    <div class="school-banner">
        <h3 style="margin:0;">🏫 {st.session_state.s_school_name} <span style="font-size:13px;">(Code: {st.session_state.s_school_code})</span></h3>
        <p style="margin:4px 0 0 0;">👩‍🏫 <b>{st.session_state.s_full_name}</b> • 🎓 {st.session_state.s_role} • 📚 {st.session_state.s_assigned_class} ({st.session_state.s_assigned_subject})</p>
    </div>
    """, unsafe_allow_html=True)
with top3:
    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.sch_logged_in = False
        st.rerun()

if st.session_state.get("s_is_principal"):
    with st.expander("🔒 Udhibiti wa Mkuu wa Shule (Principal Vault — Walimu & Ruhusa)", expanded=False):
        t_list = get_school_teachers(st.session_state.s_school_code)
        for t_em, t_nm, t_rl, t_cl, t_sb, is_pr, is_ac in t_list:
            if is_pr == 0:
                c1, c2 = st.columns([4, 1])
                c1.write(f"**{t_nm}** — {t_rl} | Darasa: `{t_cl}` | Somo: `{t_sb}` | Hali: **{'Ana Ruhusa' if is_ac == 1 else 'Amefungiwa'}**")
                if is_ac == 1:
                    if c2.button("🚫 Fungia", key=f"sblk_{t_em}"):
                        toggle_teacher_access(t_em, st.session_state.s_school_code, 0)
                        st.rerun()
                else:
                    if c2.button("✅ Rudisha Ruhusa", key=f"sunblk_{t_em}"):
                        toggle_teacher_access(t_em, st.session_state.s_school_code, 1)
                        st.rerun()
g_c1, g_c2, g_c3, g_c4 = st.columns(4)
with g_c1:
    cur_choice = st.selectbox("🌍 Nchi & Mtaala (Curriculum):", list(COUNTRY_TZ.keys()))
    st.session_state.active_tz = COUNTRY_TZ.get(cur_choice, "Africa/Nairobi")
with g_c2:
    all_levels = [
        "Grade 1 (CBC Lower Primary)", "Grade 2 (CBC Lower Primary)", "Grade 3 (CBC Lower Primary)",
        "Grade 4 (CBC Upper Primary)", "Grade 5 (CBC Upper Primary)", "Grade 6 (CBC KPSEA)",
        "Grade 7 (CBC Junior School)", "Grade 8 (CBC Junior School)", "Grade 9 (CBC KJSEA)",
        "Grade 10 (CBC Senior School)", "Grade 11 (CBC Senior School)", "Grade 12 (CBC Senior School)",
        "Form 3 (8-4-4 Transition)", "Form 4 (8-4-4 Final Cohort hadi 2027)",
        "TVET / Technical College", "University Undergraduate / Postgraduate", "International Class / Year"
    ]
    sel_class = st.selectbox("🎓 Darasa / Ngazi (Class / Grade):", all_levels, index=9)
with g_c3:
    sel_term = st.selectbox("📅 Muhula (Term / Semester):", ["Term 1", "Term 2", "Term 3", "Semester 1", "Semester 2"])
with g_c4:
    sel_year = st.text_input("🗓️ Mwaka (Year):", value=str(local_now().year))

tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs([
    "✍️ 1. AI Auto-Mark Mtihani (Kamera & Batch)",
    "🏆 2. Broadsheet & Mpangilio wa Masomo",
    "💵 3. Fee Structure, Karo & Madeni",
    "👩‍🏫 4. Kazi za Walimu & Class Teacher",
    "🚪 5. Daftari la Wageni Shuleni",
    "🏛️ 6. Rekodi Zote za Shule (Principal)",
    "🤖 7. Msaidizi wa Mtaala & Somo"
])

with tab1:
    st.subheader(f"✍️ Sahihisha Mtihani Kwa Kamera ({sel_class} — {sel_term} {sel_year})")
    st.caption("Piga picha karatasi ya mtihani au pakia picha nyingi kwa pamoja. AI inasoma jina la mwanafunzi kwenye karatasi, inasahihisha, na inapiga hesabu ya Total Marks na Grade kiotomatiki.")

    m1, m2 = st.columns(2)
    with m1:
        st_subj = st.text_input("📖 Jina la Somo:", value=st.session_state.s_assigned_subject if st.session_state.s_assigned_subject != "All Subjects" else "")
    with m2:
        max_sc_in = st.number_input("💯 Jumla ya Alama za Mtihani (Out of):", min_value=10.0, value=100.0, step=10.0)

    ms_notes = st.text_area("📋 Mwongozo wa Masahihisho / Majibu Sahihi (Marking Scheme — Optional):", height=70)

    mk_mode = st.radio("📸 Chagua Njia ya Kusahihisha:", [
        "📷 Kamera ya Moja Kwa Moja (Piga Picha Karatasi)",
        "🖼️ Pakia Karatasi Nyingi Kwa Mpigo (Batch Multi-Photo Grading — hadi 100)",
        "🔢 Weka Alama Moja Kwa Moja (Direct Score Entry)"
    ], horizontal=True)

    if mk_mode == "📷 Kamera ya Moja Kwa Moja (Piga Picha Karatasi)":
        c_cam, c_info = st.columns([1.2, 1])
        with c_cam:
            ex_cam = st.camera_input("📷 Elekeza Kamera Kwenye Karatasi ya Mtihani:")
        with c_info:
            man_adm = st.text_input("🆔 Adm No (Acha wazi kama imeandikwa kwenye karatasi):", key="c_adm")
            man_name = st.text_input("👤 Jina la Mwanafunzi (Acha wazi kama limeandikwa kwenye karatasi):", key="c_nam")

        if ex_cam is not None:
            st.image(ex_cam, caption="📄 Karatasi Iliyopigwa", width=320)

        if st.button("⚡ AI Sahihisha Karatasi Hii & Hifadhi Alama", use_container_width=True):
            if not st_subj.strip() or ex_cam is None:
                st.warning("⚠️ Andika jina la somo na upige picha ya karatasi kwanza.")
            else:
                with st.spinner("🧠 AI inasoma jina la mwanafunzi na kusahihisha karatasi..."):
                    b64_ex = process_img(ex_cam, (650, 650))
                    gr_prompt = f"""You are an expert examiner for {cur_choice} ({sel_class}, Subject: {st_subj}, Out of {max_sc_in}).
                    Marking Scheme: {ms_notes or 'Grade accurately using official curriculum standards'}.
                    Read the student's Admission Number and Full Name from the top of the exam paper (if not visible, use Adm: '{man_adm or "AUTO"}', Name: '{man_name or "Student"}').
                    Grade every question shown, calculate the exact total score out of {max_sc_in}, and write clear teacher feedback.
                    Return ONLY valid JSON: {{"adm_no": "1024", "student_name": "Student Name", "score": 82, "feedback": "Detailed breakdown"}}"""
                    try:
                        vr = client.chat.completions.create(model="meta-llama/llama-4-scout-17b-16e-instruct", messages=[{"role": "user", "content": [{"type": "text", "text": gr_prompt}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_ex}"}}]}], temperature=0.1, max_tokens=1100)
                        raw_g = vr.choices[0].message.content.strip()
                        if "```json" in raw_g:
                            raw_g = raw_g.split("```json", 1)[1].split("```", 1)[0].strip()
                        elif "```" in raw_g:
                            raw_g = raw_g.split("```", 1)[1].split("```", 1)[0].strip()
                        gjson = json.loads(raw_g)
                        final_adm = man_adm.strip() or str(gjson.get("adm_no", f"ADM-{local_now().strftime('%H%M%S')}"))
                        final_nam = man_name.strip() or str(gjson.get("student_name", "Mwanafunzi"))
                        sc_val = min(float(max_sc_in), max(0.0, float(gjson.get("score", 0))))
                        pct_val = (sc_val / float(max_sc_in)) * 100.0
                        fb_val = gjson.get("feedback", "")
                        upsert_exam_mark(st.session_state.s_school_code, sel_year, sel_term, sel_class, final_adm, final_nam, st_subj, pct_val, 100.0, fb_val, st.session_state.s_full_name)
                        add_teacher_work_log(st.session_state.s_school_code, st.session_state.s_full_name, st.session_state.s_role, sel_class, "Camera Exam Marking", f"Alisahihisha {st_subj} ya {final_nam} ({final_adm}): {sc_val}/{max_sc_in}")
                        st.success(f"✅ Imesahihishwa! **{final_nam} ({final_adm})** — Alama: **{sc_val}/{max_sc_in} ({pct_val:.1f}%)** — Grade: **{calc_grade_rubric(pct_val, cur_choice + ' ' + sel_class)}**")
                        st.markdown(fb_val)
                    except Exception as e:
                        st.error(f"⚠️ Hitilafu wakati wa kusahihisha: {e}")

    elif mk_mode == "🖼️ Pakia Karatasi Nyingi Kwa Mpigo (Batch Multi-Photo Grading — hadi 100)":
        batch_files = st.file_uploader("📂 Chagua Picha Zote za Mitihani ya Wanafunzi (hadi 100):", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
        if batch_files:
            st.info(f"📑 Zimechaguliwa karatasi **{len(batch_files)}** za **{st_subj or 'Somo'}**.")
        if st.button("🚀 Sahihisha Karatasi Zote Kiotomatiki & Hifadhi Kwenye Broadsheet", use_container_width=True):
            if not st_subj.strip() or not batch_files:
                st.warning("⚠️ Andika jina la somo na uchague picha za karatasi kwanza.")
            else:
                prog = st.progress(0)
                batch_summary = []
                for idx_f, bfile in enumerate(batch_files):
                    try:
                        b64_b = process_img(bfile, (650, 650))
                        gp = f"Grade this {sel_class} {st_subj} exam out of {max_sc_in} ({cur_choice}). Scheme: {ms_notes or 'Official rubric'}. Extract student Adm No and Name from paper (fallback Name: '{bfile.name}'). Return ONLY JSON: {{\"adm_no\": \"101\", \"student_name\": \"Student Name\", \"score\": 75, \"feedback\": \"Short summary\"}}"
                        vr = client.chat.completions.create(model="meta-llama/llama-4-scout-17b-16e-instruct", messages=[{"role": "user", "content": [{"type": "text", "text": gp}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_b}"}}]}], temperature=0.1, max_tokens=800)
                        rg = vr.choices[0].message.content.strip()
                        if "```json" in rg:
                            rg = rg.split("```json", 1)[1].split("```", 1)[0].strip()
                        elif "```" in rg:
                            rg = rg.split("```", 1)[1].split("```", 1)[0].strip()
                        gj = json.loads(rg)
                        f_adm = str(gj.get("adm_no", f"B-{idx_f+1}"))
                        f_nam = str(gj.get("student_name", bfile.name))
                        sc_v = min(float(max_sc_in), max(0.0, float(gj.get("score", 0))))
                        pct_v = (sc_v / float(max_sc_in)) * 100.0
                        grd_v = calc_grade_rubric(pct_v, cur_choice + " " + sel_class)
                        upsert_exam_mark(st.session_state.s_school_code, sel_year, sel_term, sel_class, f_adm, f_nam, st_subj, pct_v, 100.0, gj.get("feedback", ""), st.session_state.s_full_name)
                        batch_summary.append({"Namba": idx_f + 1, "Adm No": f_adm, "Jina la Mwanafunzi": f_nam, "Somo": st_subj, "Alama (%)": round(pct_v, 1), "Grade / Rubric": grd_v})
                    except Exception:
                        batch_summary.append({"Namba": idx_f + 1, "Adm No": "-", "Jina la Mwanafunzi": bfile.name, "Somo": st_subj, "Alama (%)": 0.0, "Grade / Rubric": "Imeshindwa kusoma"})
                    prog.progress((idx_f + 1) / len(batch_files))
                add_teacher_work_log(st.session_state.s_school_code, st.session_state.s_full_name, st.session_state.s_role, sel_class, "Batch Exam Marking", f"Alisahihisha karatasi {len(batch_files)} za {st_subj}")
                st.success(f"🎉 Karatasi zote **{len(batch_files)}** za **{st_subj}** zimesahihishwa na kuhifadhiwa!")
                st.dataframe(pd.DataFrame(batch_summary), use_container_width=True)

    else:
        d1, d2, d3 = st.columns(3)
        with d1:
            d_adm = st.text_input("🆔 Adm No:")
        with d2:
            d_nam = st.text_input("👤 Jina la Mwanafunzi:")
        with d3:
            d_sc = st.number_input("🔢 Alama Aliyopata:", min_value=0.0, max_value=float(max_sc_in), value=70.0, step=1.0)
        d_fb = st.text_input("💬 Maoni ya Mwalimu (Optional):")
        if st.button("💾 Hifadhi Alama Kwenye Broadsheet", use_container_width=True):
            if d_adm.strip() and d_nam.strip() and st_subj.strip():
                pct_val = (float(d_sc) / float(max_sc_in)) * 100.0
                upsert_exam_mark(st.session_state.s_school_code, sel_year, sel_term, sel_class, d_adm, d_nam, st_subj, pct_val, 100.0, d_fb or "Entered by Teacher", st.session_state.s_full_name)
                st.success(f"✅ Alama ya {d_nam} ({st_subj}: {pct_val:.1f}%) imehifadhiwa!")
            else:
                st.warning("⚠️ Tafadhali jaza Adm No, Jina la Mwanafunzi, na Somo.")
with tab2:
    st.subheader(f"🏆 Matokeo Kamili ya Darasa — {sel_class} ({sel_term} {sel_year})")
    st.caption("Kila somo linaonyesha alama ya mwanafunzi; somo ambalo hakufanya limeachwa wazi (Blank). Wanafunzi wamepangwa kuanzia Namba 1 hadi wa mwisho.")

    all_marks = get_exam_marks(st.session_state.s_school_code)
    cls_marks = [m for m in all_marks if m[1] == sel_year and m[2] == sel_term and m[3] == sel_class]

    if cls_marks:
        subjects_list = sorted(list({m[6].strip().title() for m in cls_marks}))
        students_map = {}
        for m in cls_marks:
            adm = m[4].strip()
            if adm not in students_map:
                students_map[adm] = {"Adm No": adm, "Jina la Mwanafunzi": m[5].strip(), "scores": {}}
            students_map[adm]["scores"][m[6].strip().title()] = round(float(m[7]), 1)

        broadsheet_rows = []
        for adm, info in students_map.items():
            row_dict = {"Adm No": info["Adm No"], "Jina la Mwanafunzi": info["Jina la Mwanafunzi"]}
            done_scores = []
            for sb in subjects_list:
                if sb in info["scores"]:
                    row_dict[sb] = info["scores"][sb]
                    done_scores.append(info["scores"][sb])
                else:
                    row_dict[sb] = ""
            tot_m = round(sum(done_scores), 1)
            mean_m = round(tot_m / len(done_scores), 1) if done_scores else 0.0
            row_dict["Masomo Aliyofanya"] = len(done_scores)
            row_dict["Total Marks"] = tot_m
            row_dict["Mean (%)"] = mean_m
            row_dict["Grade / CBC Rubric"] = calc_grade_rubric(mean_m, cur_choice + " " + sel_class)
            broadsheet_rows.append(row_dict)

        broadsheet_rows.sort(key=lambda x: (x["Total Marks"], x["Mean (%)"]), reverse=True)
        final_ranked = []
        for pos_idx, r in enumerate(broadsheet_rows, 1):
            ordered_r = {"Namba (Pos)": pos_idx}
            ordered_r.update(r)
            final_ranked.append(ordered_r)

        bs_df = pd.DataFrame(final_ranked)
        st.dataframe(bs_df, use_container_width=True)
        st.download_button(f"📥 Pakua Broadsheet ya {sel_class} ({sel_term} {sel_year}) Kama Excel (.CSV)", data=bs_df.to_csv(index=False).encode("utf-8"), file_name=f"{st.session_state.s_school_name.replace(' ','_')}_{sel_class.split(' ')[0]}_Broadsheet.csv", mime="text/csv", use_container_width=True)

        st.markdown("---")
        st.markdown(f"#### 📚 Mpangilio wa Masomo & Wastani wa Darasa — {sel_class} (Subject Mean & Ranking)")
        subj_summary = []
        for sb in subjects_list:
            sb_scores = [float(m[7]) for m in cls_marks if m[6].strip().title() == sb]
            sb_mean = round(sum(sb_scores) / len(sb_scores), 2) if sb_scores else 0.0
            subj_summary.append({
                "Somo (Subject)": sb,
                "Waliofanya Mtihani": len(sb_scores),
                "Jumla ya Alama": round(sum(sb_scores), 1),
                "Wastani (Subject Mean %)": sb_mean,
                "Subject Mean Grade": calc_grade_rubric(sb_mean, cur_choice + " " + sel_class)
            })
        subj_summary.sort(key=lambda x: x["Wastani (Subject Mean %)"], reverse=True)
        ranked_subjs = []
        for s_pos, s_item in enumerate(subj_summary, 1):
            r_s = {"Namba": s_pos}
            r_s.update(s_item)
            ranked_subjs.append(r_s)
        st.dataframe(pd.DataFrame(ranked_subjs), use_container_width=True)
    else:
        st.info(f"Bado hakuna alama zilizorekodiwa kwa **{sel_class} — {sel_term} {sel_year}**. Anza kusahihisha kwenye **Tab 1**.")

with tab3:
    st.subheader(f"💵 Muundo wa Karo (Fee Structure), Malipo & Madeni ({st.session_state.s_school_name})")
    st.caption("Weka muundo wa karo wa kila darasa na muhula, kisha ufuatilie nani amelipa yote, nani ana deni, na nani hajalipa kabisa kwa mpangilio wa madarasa.")
    st.markdown("#### ⚡ Ingiza Kwa Haraka Kwa AI (Andika Jina, Adm No, Darasa & Kiasi)")
    quick_fee_txt = st.text_input("✍️ Andika hapa:", key="qf_ai_txt")
    if st.button("🤖 AI Panga Kwenye Jedwali la School Fees", use_container_width=True):
        if len(quick_fee_txt.strip()) < 5:
            st.warning("⚠️ Tafadhali andika jina la mwanafunzi, darasa, na kiasi alicholipa.")
        else:
            with st.spinner("🧠 AI inatenganisha Jina, Adm No, Darasa, Kiasi, na kukokotoa Balance..."):
                m_fs = [x for x in get_fee_structures(st.session_state.s_school_code) if x[1] == sel_year and x[2] == sel_term and x[3] == sel_class]
                req_f = float(m_fs[0][7]) if m_fs else 25000.0
                p_ai = f"""Extract school fee payment details from: '{quick_fee_txt}'.
                Default class if not mentioned: '{sel_class}'.
                Default total required fee if not mentioned: {req_f}.
                Return ONLY valid JSON: {{"class_level": "{sel_class}", "adm_no": "AUTO", "student_name": "", "total_fee": {req_f}, "amount_paid": 0, "payment_mode": "M-Pesa / Bank"}}"""
                try:
                    avail_models = [m.id for m in client.models.list().data if "whisper" not in m.id.lower() and "guard" not in m.id.lower()]
                    chosen_model = next((m for m in avail_models if "llama" in m.lower() or "gpt" in m.lower() or "qwen" in m.lower() or "gemma" in m.lower()), avail_models[0])
                    r_ai = client.chat.completions.create(
                        model=chosen_model,
                        messages=[{"role": "user", "content": p_ai}],
                        temperature=0.1,
                        max_tokens=500
                    )
                    raw_f = r_ai.choices[0].message.content.strip()
                    if "```json" in raw_f:
                        raw_f = raw_f.split("```json", 1)[1].split("```", 1).strip()
                    elif "```" in raw_f:
                        raw_f = raw_f.split("```", 1).split("```", 1)[0].strip()
                    elif "{" in raw_f and "}" in raw_f:
                        raw_f = raw_f[raw_f.find("{"):raw_f.rfind("}")+1]
                    fj = json.loads(raw_f)
                    target_cls = str(fj.get("class_level") or sel_class).strip()
                    paid_amt = float(fj.get("amount_paid", 0))
                    s_nam_ai = str(fj.get("student_name", "")).strip()
                    if not s_nam_ai or s_nam_ai.lower() in ["student", "student name", "unknown", "none"]:
                        st.warning("⚠️ Tafadhali taja jina la mwanafunzi na kiasi alicholipa kwenye sentensi yako.")
                    else:
                        record_student_fee(
                            st.session_state.s_school_code, sel_year, sel_term, target_cls,
                            str(fj.get("adm_no", "AUTO")), s_nam_ai,
                            float(fj.get("total_fee", req_f)), paid_amt,
                            str(fj.get("payment_mode", "M-Pesa / Bank"))
                        )
                        add_teacher_work_log(st.session_state.s_school_code, st.session_state.s_full_name, st.session_state.s_role, target_cls, "AI Fee Entry", f"Malipo ya karo: {s_nam_ai} (+{paid_amt:,.2f})")
                        st.success(f"✅ Imepangwa Kwenye School Fees ({target_cls}): **{s_nam_ai}** (Adm: `{fj.get('adm_no')}`) — Ameongeza: **{paid_amt:,.2f}**")
                        st.rerun()
                except Exception as e:
                    st.error(f"⚠️ Imeshindwa kusoma sentensi: {e}")
    st.markdown("---")
    if st.session_state.get("s_is_principal") or "Bursar" in st.session_state.s_role or "Deputy" in st.session_state.s_role:
        with st.expander("⚙️ Weka / Sasisha Muundo wa Karo (Set Fee Structure)", expanded=False):
            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                f_tuit = st.number_input("📚 Tuition Fee:", min_value=0.0, value=15000.0, step=500.0)
            with fc2:
                f_brd = st.number_input("🍽️ Boarding / Lunch Fee:", min_value=0.0, value=8000.0, step=500.0)
            with fc3:
                f_act = st.number_input("⚽ Activity, Lab & Exam Fee:", min_value=0.0, value=2500.0, step=500.0)
            if st.button(f"💾 Hifadhi Fee Structure ya {sel_class} ({sel_term} {sel_year})", use_container_width=True):
                save_fee_structure(st.session_state.s_school_code, sel_year, sel_term, sel_class, f_tuit, f_brd, f_act)
                st.success(f"✅ Fee Structure ya {sel_class} ({sel_term} {sel_year}) imehifadhiwa!")
                st.rerun()

    fee_structs = get_fee_structures(st.session_state.s_school_code)
    if fee_structs:
        st.markdown("#### 📋 Muundo wa Karo Uliohifadhiwa (Fee Structure by Class & Term)")
        fs_df = pd.DataFrame(fee_structs, columns=["ID", "Mwaka", "Muhula", "Darasa", "Tuition", "Boarding/Lunch", "Activity/Exam", "Jumla ya Karo"])
        st.dataframe(fs_df, use_container_width=True)

    st.markdown("---")
    st.markdown(f"#### 💳 Rekodi Malipo ya Karo ya Mwanafunzi ({sel_class} — {sel_term} {sel_year})")
    matched_fs = [x for x in fee_structs if x[1] == sel_year and x[2] == sel_term and x[3] == sel_class]
    default_req_fee = float(matched_fs[0][7]) if matched_fs else 25000.0

    sf1, sf2, sf3, sf4 = st.columns(4)
    with sf1:
        f_adm = st.text_input("🆔 Adm No:", key="f_adm")
    with sf2:
        f_sname = st.text_input("👤 Jina la Mwanafunzi:", key="f_snm")
    with sf3:
        f_req = st.number_input("💵 Karo Inayotakiwa (Total Fee):", min_value=0.0, value=default_req_fee, step=500.0)
    with sf4:
        f_paid = st.number_input("✅ Kiasi Alicholipa Sasa:", min_value=0.0, value=0.0, step=500.0)
    f_mode = st.selectbox("🏦 Njia ya Malipo:", ["Bank Deposit / Paybill", "M-Pesa", "Bursary / NG-CDF / County Scholarship", "Cash / Cheque"])

    if st.button("💾 Hifadhi Malipo ya Karo", use_container_width=True):
        if f_adm.strip() and f_sname.strip():
            record_student_fee(st.session_state.s_school_code, sel_year, sel_term, sel_class, f_adm, f_sname, f_req, f_paid, f_mode)
            add_teacher_work_log(st.session_state.s_school_code, st.session_state.s_full_name, st.session_state.s_role, sel_class, "Fee Payment", f"Malipo ya karo kwa {f_sname} ({f_adm}): {f_paid:,.2f}")
            st.success("✅ Malipo ya karo yamehifadhiwa!")
            st.rerun()
        else:
            st.warning("⚠️ Weka Adm No na Jina la Mwanafunzi.")

    all_fees = get_student_fees(st.session_state.s_school_code)
    if all_fees:
        st.markdown("---")
        st.markdown("#### 📊 Ripoti ya Karo & Madeni (Chuja Kwa Darasa au Hali ya Malipo)")
        fee_rows = []
        for idx_f, r in enumerate(all_fees, 1):
            tot_f, paid_f, bal_f = float(r[6]), float(r[7]), float(r[8])
            status_f = "✅ Amelipa Yote (Cleared)" if bal_f <= 0 else ("❌ Hajalipa Kabisa (Unpaid)" if paid_f <= 0 else "⚠️ Ana Deni (Partial)")
            fee_rows.append({
                "Namba": idx_f,
                "Mwaka": r[1],
                "Muhula": r[2],
                "Darasa": r[3],
                "Adm No": r[4],
                "Jina la Mwanafunzi": r[5],
                "Karo Inayotakiwa": tot_f,
                "Amelipa": paid_f,
                "Deni Lililobaki": bal_f,
                "Hali ya Malipo": status_f,
                "Njia": r[9],
                "Tarehe": r[10]
            })
        fdf = pd.DataFrame(fee_rows)

        flt1, flt2 = st.columns(2)
        with flt1:
            class_opts = ["Madarasa Yote (All Classes)"] + sorted(list(fdf["Darasa"].unique()))
            sel_fee_cls = st.selectbox("🎓 Chuja Kwa Darasa:", class_opts, key="flt_fee_cls")
        with flt2:
            sel_fee_stat = st.selectbox("🔍 Chuja Kwa Hali ya Malipo:", [
                "Wote (All Students)",
                "⚠️ Wenye Madeni Pekee (Balance > 0)",
                "✅ Waliomaliza Karo Pekee (Cleared)",
                "❌ Hajalipa Kabisa (Unpaid)"
            ], key="flt_fee_stat")

        if sel_fee_cls != "Madarasa Yote (All Classes)":
            fdf = fdf[fdf["Darasa"] == sel_fee_cls]
        if sel_fee_stat == "⚠️ Wenye Madeni Pekee (Balance > 0)":
            fdf = fdf[fdf["Deni Lililobaki"] > 0]
        elif sel_fee_stat == "✅ Waliomaliza Karo Pekee (Cleared)":
            fdf = fdf[fdf["Deni Lililobaki"] <= 0]
        elif sel_fee_stat == "❌ Hajalipa Kabisa (Unpaid)":
            fdf = fdf[fdf["Amelipa"] <= 0]

        fm1, fm2, fm3, fm4 = st.columns(4)
        fm1.metric("💵 Jumla ya Karo Zote", f"{fdf['Karo Inayotakiwa'].sum():,.2f}")
        fm2.metric("✅ Karo Iliyolipwa", f"{fdf['Amelipa'].sum():,.2f}")
        fm3.metric("⚠️ Jumla ya Madeni", f"{fdf['Deni Lililobaki'].sum():,.2f}")
        fm4.metric("✅ Waliomaliza Karo", f"{len(fdf[fdf['Deni Lililobaki'] <= 0])} / {len(fdf)}")

        st.dataframe(fdf, use_container_width=True)
        st.download_button("📥 Pakua Ripoti ya Karo Kama Excel (.CSV)", data=fdf.to_csv(index=False).encode("utf-8"), file_name=f"{st.session_state.s_school_name.replace(' ','_')}_Fees_Report.csv", mime="text/csv", use_container_width=True)
with tab4:
    st.subheader(f"👩‍🏫 Kumbukumbu za Kazi za Kila Mwalimu & Class Teacher ({st.session_state.s_school_name})")
    st.caption("Kazi ya Mwalimu wa Somo, Mwalimu wa Darasa (Class Teacher), HOD, na Principal zinarekodiwa kiotomatiki ili Principal aone maendeleo ya kila darasa.")

    w_c1, w_c2 = st.columns(2)
    with w_c1:
        w_act = st.selectbox("📌 Aina ya Kazi / Ripoti:", [
            "Class Teacher Attendance & Roll Call (Mahudhurio ya Darasa)",
            "Lesson Taught / Syllabus Coverage (Kufundisha & Silabasi)",
            "Student Discipline & Guidance (Nidhamu & Ushauri)",
            "CBC Practical / Project Assessment (Tathmini ya Vitendo)",
            "Departmental / Principal Administrative Note"
        ])
    with w_c2:
        w_cls_in = st.text_input("🎓 Darasa Husika:", value=sel_class)
    w_det_in = st.text_area("📝 Maelezo ya Kazi Iliyofanyika:", height=80)

    if st.button("💾 Hifadhi Ripoti ya Kazi Yako", use_container_width=True) and w_det_in.strip():
        add_teacher_work_log(st.session_state.s_school_code, st.session_state.s_full_name, st.session_state.s_role, w_cls_in, w_act, w_det_in)
        st.success("✅ Ripoti ya kazi yako imehifadhiwa na kuonekana kwa Principal!")
        st.rerun()

    w_logs = get_teacher_work_logs(st.session_state.s_school_code)
    if w_logs:
        wdf = pd.DataFrame(w_logs, columns=["ID", "Tarehe", "Saa", "Jina la Mwalimu", "Wadhifa", "Darasa", "Aina ya Kazi", "Maelezo"])
        st.dataframe(wdf, use_container_width=True)
        st.download_button("📥 Pakua Kazi za Walimu Kama Excel (.CSV)", data=wdf.to_csv(index=False).encode("utf-8"), file_name=f"{st.session_state.s_school_name.replace(' ','_')}_Teachers_Work_Log.csv", mime="text/csv", use_container_width=True)

with tab5:
    st.subheader(f"🚪 Daftari la Wageni Shuleni ({st.session_state.s_school_name})")
    vc1, vc2, vc3, vc4 = st.columns(4)
    with vc1:
        v_nm = st.text_input("👤 Jina la Mgeni:")
    with vc2:
        v_id = st.text_input("🆔 ID No / Simu:")
    with vc3:
        v_prp = st.text_input("📋 Sababu ya Kuja:")
    with vc4:
        v_hst = st.text_input("🏫 Anayemwona (Principal / Class Teacher):")

    if st.button("✅ Sajili Mgeni Anapoingia Shuleni", use_container_width=True) and v_nm.strip() and v_prp.strip():
        add_school_visitor(st.session_state.s_school_code, v_nm, v_id, v_prp, v_hst)
        st.success(f"✅ Mgeni {v_nm} amesajiliwa!")
        st.rerun()

    s_vis = get_school_visitors(st.session_state.s_school_code)
    if s_vis:
        vdf = pd.DataFrame(s_vis, columns=["ID", "Tarehe", "Saa Kuingia", "Saa Kutoka", "Jina la Mgeni", "ID/Simu", "Sababu", "Alipokwenda"])
        st.dataframe(vdf, use_container_width=True)
        in_vis = [x for x in s_vis if x[3] == "Ndani ya Shule"]
        if in_vis:
            s_out = st.selectbox("🚶 Mgeni Anayetoka Shuleni Sasa:", [f"#{x[0]} | {x[4]} (Aliingia {x[2]})" for x in in_vis])
            if st.button("🕒 Thibitisha Saa ya Kutoka (Time Out)", use_container_width=True):
                signout_school_visitor(int(s_out.split("|")[0].replace("#", "").strip()), st.session_state.s_school_code)
                st.rerun()

with tab6:
    st.subheader(f"🏛️ Kituo Kikuu cha Rekodi Zote za Shule ({st.session_state.s_school_name})")
    st.caption("Hifadhi kitu chochote kinachohusu shule (Vitabu, Maabara, Basi la Shule, Chakula/Bohari, Mali za Shule, Matukio) na utafute kwa AI wakati wowote.")
    st.markdown("#### ⚡ AI Smart Sorting (Andika Chochote — AI Itakipanga Kwenye Jedwali Lake Sahihi)")
    uni_txt = st.text_input("✍️ Andika taarifa (iwe ni School Fees, Results, Bohari, au Mali za Shule):", key="uni_ai_sort")
    if st.button("🤖 AI Tambua & Panga Mahali Pake", use_container_width=True):
        if uni_txt.strip():
            with st.spinner("🧠 AI inachambua aina ya taarifa na kuiweka kwenye jedwali lake..."):
                m_fs = [x for x in get_fee_structures(st.session_state.s_school_code) if x[1] == sel_year and x[2] == sel_term and x[3] == sel_class]
                req_f = float(m_fs[0][7]) if m_fs else 25000.0
                u_prompt = f"""Classify and extract this school record: '{uni_txt}'.
                Categories: 'FEES', 'RESULTS', or 'ARCHIVE'.
                If FEES: return {{"type":"FEES","adm_no":"AUTO","student_name":"Name","total_fee":{req_f},"amount_paid":5000,"payment_mode":"M-Pesa/Bank"}}
                If RESULTS: return {{"type":"RESULTS","adm_no":"AUTO","student_name":"Name","subject":"Math","score":80}}
                If ARCHIVE: return {{"type":"ARCHIVE","category":"Vitabu & Maabara / Bohari / Mali","item":"Item Name","qty":"10","details":"Full details"}}
                Return ONLY valid JSON."""
                try:
                    ur = client.chat.completions.create(model="openai/gpt-oss-120b", messages=[{"role": "user", "content": u_prompt}], temperature=0.1, max_tokens=350)
                    raw_u = ur.choices[0].message.content.strip()
                    if "```json" in raw_u:
                        raw_u = raw_u.split("```json", 1)[1].split("```", 1).strip()
                    elif "```" in raw_u:
                        raw_u = raw_u.split("```", 1).split("```", 1)[0].strip()
                    uj = json.loads(raw_u)
                    rtype = uj.get("type", "ARCHIVE").upper()
                    if rtype == "FEES":
                        record_student_fee(st.session_state.s_school_code, sel_year, sel_term, sel_class, str(uj.get("adm_no", "AUTO")), str(uj.get("student_name", "Student")), float(uj.get("total_fee", req_f)), float(uj.get("amount_paid", 0)), str(uj.get("payment_mode", "M-Pesa/Bank")))
                        st.success(f"✅ Imepelekwa **Tab 3 (School Fees)** na kujumlishwa kwa **{uj.get('student_name')}** (+{float(uj.get('amount_paid', 0)):,.2f})!")
                    elif rtype == "RESULTS":
                        upsert_exam_mark(st.session_state.s_school_code, sel_year, sel_term, sel_class, str(uj.get("adm_no", "AUTO")), str(uj.get("student_name", "Student")), str(uj.get("subject", "General")), float(uj.get("score", 0)), 100.0, "AI Smart Entry", st.session_state.s_full_name)
                        st.success(f"✅ Imepelekwa **Tab 2 (Broadsheet Results)** kwa **{uj.get('student_name')}** ({uj.get('subject')}: {uj.get('score')}%)!")
                    else:
                        add_school_archive(st.session_state.s_school_code, st.session_state.s_school_name, str(uj.get("category", "Rekodi ya Shule")), str(uj.get("item", "Rekodi")), str(uj.get("details", uni_txt)), str(uj.get("qty", "-")), st.session_state.s_full_name)
                        st.success(f"✅ Imehifadhiwa kwenye **Kumbukumbu Kuu ya Shule**: **{uj.get('item')}**!")
                    st.rerun()
                except Exception as e:
                    st.error(f"⚠️ Hitilafu: {e}")
    st.markdown("---")
    ac1, ac2, ac3 = st.columns(3)
    with ac1:
        a_cat = st.selectbox("📂 Kitengo cha Rekodi:", [
            "Vitabu & Maabara (Library & Lab Equipment)",
            "Chakula & Bohari ya Shule (Kitchen & Store)",
            "Usafiri & Basi la Shule (School Transport)",
            "Majengo & Mali za Shule (School Assets & Maintenance)",
            "Matukio & Utawala (Principal Administration)",
            "Nyingineyo (Other School Record)"
        ])
    with ac2:
        a_sub = st.text_input("🏷️ Jina la Kifaa / Tukio / Mhusika:")
    with ac3:
        a_qty = st.text_input("🔢 Idadi / Kiasi / Gharama:")
    a_det = st.text_area("📝 Maelezo Kamili ya Rekodi:", height=80)

    if st.button("💾 Hifadhi Kwenye Kumbukumbu Kuu ya Shule", use_container_width=True) and a_sub.strip() and a_det.strip():
        add_school_archive(st.session_state.s_school_code, st.session_state.s_school_name, a_cat, a_sub, a_det, a_qty or "-", st.session_state.s_full_name)
        st.success("✅ Rekodi imehifadhiwa kwenye kumbukumbu kuu ya shule!")
        st.rerun()

    arch_recs = get_school_archive(st.session_state.s_school_code)
    if arch_recs:
        adf = pd.DataFrame(arch_recs, columns=["ID", "Jina la Shule", "Tarehe", "Saa", "Kitengo", "Kifaa / Tukio", "Maelezo Kamili", "Idadi / Kiasi", "Aliyerekodi"])
        q_arch = st.text_input("🔍 Uliza AI Ikutafutie Kitu Chochote Kwenye Rekodi za Shule:")
        if q_arch.strip():
            toks = [t.lower() for t in q_arch.strip().split() if len(t) > 1]
            adf = adf[adf.apply(lambda r: any(tk in str(r.values).lower() for tk in toks), axis=1)]
        st.dataframe(adf, use_container_width=True)
        st.download_button("📥 Pakua Rekodi Zote za Shule Kama Excel (.CSV)", data=adf.to_csv(index=False).encode("utf-8"), file_name=f"{st.session_state.s_school_name.replace(' ','_')}_Master_Archive.csv", mime="text/csv", use_container_width=True)

with tab7:
    st.subheader(f"🤖 Msaidizi wa Mwalimu & Mtaala ({cur_choice})")
    if "tch_chat" not in st.session_state:
        st.session_state.tch_chat = []
    q_tch = st.chat_input("Uliza AI kuandaa Lesson Plan (CBC/8-4-4), mtihani, marking scheme, au uchambuzi wa matokeo...")
    if q_tch:
        st.session_state.tch_chat.append({"role": "user", "content": q_tch})
        sys_p = f"You are an expert Curriculum & Pedagogical AI supporting {st.session_state.s_full_name} ({st.session_state.s_role}) at {st.session_state.s_school_name} under {cur_choice} ({sel_class}). Provide practical, accurate lesson plans, CBC rubrics, exam questions, and marking schemes."
        res_t = client.chat.completions.create(model="openai/gpt-oss-120b", messages=[{"role": "system", "content": sys_p}] + st.session_state.tch_chat[-10:], temperature=0.3, max_tokens=1600)
        st.session_state.tch_chat.append({"role": "assistant", "content": res_t.choices[0].message.content})
    for m in st.session_state.tch_chat:
        with st.chat_message(m["role"], avatar="👩‍🏫" if m["role"] == "user" else "🏫"):
            st.markdown(m["content"])
            
            
            
                            
                
    
                  
