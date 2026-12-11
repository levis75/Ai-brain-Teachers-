import streamlit as st
from google import genai
from google.genai import types
from groq import Groq
from ddgs import DDGS
from io import BytesIO
from docx import Document
import hashlib
import re

try:
    import psycopg2
    HAS_PG = True
except ImportError:
    HAS_PG = False

st.set_page_config(page_title="AI Brain Teachers", page_icon="🏫", layout="wide")

st.markdown("""
<style>
[data-testid="stAppViewContainer"] {
    background: linear-gradient(135deg, #09152B 0%, #0F2346 100%);
    color: #F8FAFC;
    font-family: 'Segoe UI', sans-serif;
}
[data-testid="stSidebar"] {
    background: #081224;
    border-right: 1px solid rgba(96, 165, 250, 0.25);
}
h1, h2, h3 { color: #60A5FA !important; font-weight: 800 !important; }
p, label, .stMarkdown { color: #F8FAFC !important; }
input, textarea, div[data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border-radius: 10px !important;
}
.stButton button, [data-testid="stDownloadButton"] button, [data-testid="stFormSubmitButton"] button {
    background: linear-gradient(90deg, #2563EB 0%, #06B6D4 100%) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 12px !important;
    font-weight: 700 !important;
}
.stButton button p, [data-testid="stDownloadButton"] button p, [data-testid="stFormSubmitButton"] button p {
    color: #FFFFFF !important;
}
</style>
""", unsafe_allow_html=True)

def make_docx_bytes(title_text, body_text):
    doc = Document()
    doc.add_heading("AI Brain Teachers — Official School Document", level=0)
    doc.add_heading(title_text, level=1)
    for line in body_text.split("\n"):
        clean_line = line.replace("**", "").replace("###", "").replace("##", "").strip()
        if clean_line:
            doc.add_paragraph(clean_line)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()

def get_db():
    if not HAS_PG:
        return None
    db_url = st.secrets.get("DATABASE_URL") or st.secrets.get("DATABASE_URL_POOLED")
    if not db_url:
        return None
    try:
        return psycopg2.connect(db_url)
    except Exception:
        return None

def init_db():
    conn = get_db()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS teacher_users (
                        id SERIAL PRIMARY KEY,
                        full_name TEXT NOT NULL,
                        email TEXT UNIQUE NOT NULL,
                        password_hash TEXT NOT NULL,
                        school_name TEXT NOT NULL,
                        school_code TEXT NOT NULL,
                        role TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS student_marks (
                        id SERIAL PRIMARY KEY,
                        school_code TEXT NOT NULL,
                        teacher_email TEXT NOT NULL,
                        teacher_name TEXT,
                        student_name TEXT NOT NULL,
                        class_grade TEXT NOT NULL,
                        subject TEXT NOT NULL,
                        term TEXT NOT NULL,
                        score NUMERIC NOT NULL,
                        max_score NUMERIC NOT NULL,
                        weak_topic TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                cur.execute("ALTER TABLE student_marks ADD COLUMN IF NOT EXISTS teacher_name TEXT;")
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS school_students (
                        id SERIAL PRIMARY KEY,
                        school_code TEXT NOT NULL,
                        adm_no TEXT NOT NULL,
                        full_name TEXT NOT NULL,
                        class_grade TEXT NOT NULL,
                        parent_phone TEXT,
                        fee_billed NUMERIC DEFAULT 0,
                        fee_paid NUMERIC DEFAULT 0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(school_code, adm_no)
                    );
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS school_attendance (
                        id SERIAL PRIMARY KEY,
                        school_code TEXT NOT NULL,
                        adm_no TEXT NOT NULL,
                        student_name TEXT NOT NULL,
                        class_grade TEXT NOT NULL,
                        att_date DATE DEFAULT CURRENT_DATE,
                        status TEXT NOT NULL,
                        recorded_by TEXT NOT NULL
                    );
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS school_inventory (
                        id SERIAL PRIMARY KEY,
                        school_code TEXT NOT NULL,
                        item_name TEXT NOT NULL,
                        category TEXT NOT NULL,
                        quantity INTEGER NOT NULL,
                        recorded_by TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS school_budgets (
                        id SERIAL PRIMARY KEY,
                        school_code TEXT NOT NULL,
                        vote_head TEXT NOT NULL,
                        allocated_amount NUMERIC DEFAULT 0,
                        spent_amount NUMERIC DEFAULT 0,
                        term TEXT NOT NULL,
                        updated_by TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
            conn.commit()
        except Exception:
            pass
        finally:
            conn.close()

init_db()

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def save_student_mark(school_code, teacher_email, teacher_name, student_name, class_grade, subject, term, score, max_score, weak_topic=""):
    conn = get_db()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO student_marks
                       (school_code, teacher_email, teacher_name, student_name, class_grade, subject, term, score, max_score, weak_topic)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (school_code, teacher_email, teacher_name.strip(), student_name.strip(), class_grade, subject.strip(), term, float(score), float(max_score), weak_topic.strip())
                )
            conn.commit()
        except Exception:
            pass
        finally:
            conn.close()

def fetch_school_marks(school_code, class_grade=None):
    conn = get_db()
    if conn:
        try:
            with conn.cursor() as cur:
                if class_grade and class_grade != "All Classes":
                    cur.execute(
                        "SELECT id, student_name, class_grade, subject, term, score, max_score, weak_topic, COALESCE(teacher_name, teacher_email), created_at FROM student_marks WHERE school_code = %s AND class_grade = %s ORDER BY id DESC",
                        (school_code, class_grade)
                    )
                else:
                    cur.execute(
                        "SELECT id, student_name, class_grade, subject, term, score, max_score, weak_topic, COALESCE(teacher_name, teacher_email), created_at FROM student_marks WHERE school_code = %s ORDER BY id DESC",
                        (school_code,)
                    )
                rows = cur.fetchall()
            conn.close()
            return rows
        except Exception:
            conn.close()
    return []

GEMINI_KEY = st.secrets.get("GEMINI_API_KEY", "")
gemini_client = genai.Client(api_key=GEMINI_KEY) if GEMINI_KEY else None

def live_web_search(query, country_name=""):
    try:
        with DDGS() as ddgs:
            res = list(ddgs.text(f"{query} {country_name} syllabus curriculum", max_results=4))
        return "\n".join([f"- {r.get('title', '')}: {r.get('body', '')}" for r in res]) if res else ""
    except Exception:
        return ""

def generate_teacher_ai(user_prompt, role_desc="Master Teacher", country_ctx="Kenya", curr_ctx="CBC / 8-4-4", level_ctx="Secondary"):
    sources = live_web_search(user_prompt[:85], country_ctx)
    full_prompt = (
        f"Role: {role_desc} at AI Brain Teachers.\n"
        f"Country: {country_ctx} | Curriculum: {curr_ctx} | Class/Level: {level_ctx}\n"
        f"Web Context: {sources}\n\n"
        f"Teacher's Request:\n{user_prompt}\n\n"
        "STRICT INSTRUCTIONS:\n"
        "1. STRICT LANGUAGE MATCH: Reply 100% in the EXACT language used by the teacher (English, Kiswahili, French, etc.).\n"
        "2. COMPLETE & ACCURATE: Use only verified data provided in the prompt. Never invent teacher names, student names, or scores.\n"
        "3. Format cleanly with markdown headings and structured tables."
    )

    if gemini_client:
        candidate_models = ["gemini-3.8-flash", "gemini-3.8-pro", "gemini-3.5-flash", "gemini-3.0-flash", "gemini-flash-latest"]
        for model_id in candidate_models:
            try:
                resp = gemini_client.models.generate_content(model=model_id, contents=full_prompt)
                if resp and resp.text:
                    return resp.text
            except Exception:
                continue

    try:
        groq_c = Groq(api_key=st.secrets["GROQ_API_KEY"])
        bad_words = ("whisper", "guard", "orpheus", "tts", "audio", "vision", "playai")
        avail = [m.id for m in groq_c.models.list().data if not any(w in m.id.lower() for w in bad_words)]
        r = groq_c.chat.completions.create(
            model=avail[0],
            messages=[{"role": "user", "content": full_prompt}],
            temperature=0.3,
            max_tokens=950
        )
        return r.choices[0].message.content
    except Exception as e:
        return f"⚠️ Hitilafu ya AI: {e}"
def grade_paper_image_with_gemini(img_bytes, mime_type, grading_prompt):
    if gemini_client:
        for model_id in ["gemini-3.8-flash", "gemini-3.8-pro", "gemini-3.5-flash", "gemini-flash-latest"]:
            try:
                resp = gemini_client.models.generate_content(
                    model=model_id,
                    contents=[
                        types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
                        grading_prompt
                    ]
                )
                if resp and resp.text:
                    return resp.text
            except Exception:
                continue
    return "⚠️ Hitilafu: Hakikisha GEMINI_API_KEY ipo kwenye Streamlit Secrets."

def fetch_youtube_virtual_labs(topic, max_vids=2):
    videos = []
    try:
        with DDGS() as ddgs:
            res = list(ddgs.videos(f"{topic} science practical lab experiment simulation", max_results=max_vids))
        for v in res:
            url = v.get("content") or v.get("embed_url") or ""
            if "youtube.com" in url or "youtu.be" in url:
                videos.append((v.get("title", topic), url))
    except Exception:
        pass
    return videos

def fetch_topic_diagrams(topic, max_imgs=3):
    clean_t = re.sub(r'\b(make\s*a|write\s*a|create\s*a|project|practical|paper\s*\d+|kcse|cbc|notes|exam|past\s*papers?|form\s*\d+|grade\s*\d+)\b', '', topic, flags=re.IGNORECASE).strip()
    if not clean_t:
        clean_t = topic
    try:
        with DDGS() as ddgs:
            return list(ddgs.images(f"{clean_t} diagram apparatus anatomy structure wikimedia", region="wt-wt", safesearch="strict", max_results=max_imgs))
    except Exception:
        return []

if "teacher" not in st.session_state:
    st.session_state.teacher = None
if st.session_state.teacher is None:
    st.title("🏫 AI Brain Teachers")
    st.subheader("Mfumo wa Kidijitali wa Walimu & Shule — Ingia au Sajili Shule")

    t_in, t_reg = st.tabs(["🔐 Ingia (Teacher Login)", "📝 Sajili Mwalimu / Shule"])
    with t_in:
        with st.form("teacher_login"):
            l_email = st.text_input("Barua Pepe (Email):")
            l_pw = st.text_input("Nenosiri (Password):", type="password")
            if st.form_submit_button("Ingia Kwenye Dashibodi", use_container_width=True):
                conn = get_db()
                if conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT full_name, email, school_name, school_code, role FROM teacher_users WHERE email = %s AND password_hash = %s",
                            (l_email.strip().lower(), hash_pw(l_pw))
                        )
                        row = cur.fetchone()
                    conn.close()
                    if row:
                        st.session_state.teacher = {
                            "name": row[0], "email": row[1], "school": row[2], "code": row[3], "role": row[4]
                        }
                        st.rerun()
                    else:
                        st.error("Barua pepe au nenosiri si sahihi.")
                else:
                    st.error("Database haijaunganishwa. Weka DATABASE_URL kwenye Secrets.")

    with t_reg:
        with st.form("teacher_reg"):
            r_name = st.text_input("Jina Kamili la Mwalimu:")
            r_email = st.text_input("Barua Pepe (Email):")
            r_school = st.text_input("Jina la Shule:")
            r_code = st.text_input("Namba ya Siri ya Shule (School Code):")
            r_role = st.selectbox("Cheo Shuleni:", ["Teacher / Mwalimu", "Head of Department (HOD)", "Principal / Head of Institution"])
            r_pw = st.text_input("Tengeneza Nenosiri:", type="password")
            if st.form_submit_button("Sajili Akaunti ya Mwalimu", use_container_width=True):
                if not (r_name and r_email and r_school and r_code and r_pw):
                    st.warning("Tafadhali jaza sehemu zote.")
                else:
                    conn = get_db()
                    if conn:
                        try:
                            with conn.cursor() as cur:
                                cur.execute(
                                    "INSERT INTO teacher_users (full_name, email, password_hash, school_name, school_code, role) VALUES (%s, %s, %s, %s, %s, %s)",
                                    (r_name.strip(), r_email.strip().lower(), hash_pw(r_pw), r_school.strip(), r_code.strip(), r_role)
                                )
                            conn.commit()
                            conn.close()
                            st.success("Usajili umekamilika! Sasa ingia kupitia tab ya 'Ingia'.")
                        except Exception:
                            conn.close()
                            st.error("Barua pepe hii tayari imesajiliwa.")
                    else:
                        st.error("Database haijaunganishwa.")
    st.stop()

teacher = st.session_state.teacher
with st.sidebar:
    st.title("🏫 AI Brain Teachers")
    st.info(f"**{teacher['school']}**\n\nCode: `{teacher['code']}`")
    st.write(f"👤 **{teacher['name']}** ({teacher['role']})")
    st.divider()
    country = st.selectbox("🌍 Nchi / Mtaala:", ["Kenya (CBC / 8-4-4 KNEC)", "Tanzania (TIE / NECTA)", "Uganda (NCDC / UNEB)", "Rwanda (REB / NESA)", "Nigeria (NERDC / WAEC)", "Cambridge / International"])
    class_grade = st.selectbox("📚 Darasa / Ngazi:", [
        "Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6",
        "Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12",
        "Form 1", "Form 2", "Form 3", "Form 4", "College / University"
    ])
    term = st.selectbox("🗓️ Muhula (Term):", ["Term 1", "Term 2", "Term 3"])
    st.divider()
    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.teacher = None
        st.rerun()

st.title(f"🏫 {teacher['school']} — AI Teacher Workspace")
st.caption(f"Mtaala: **{country}** | Darasa: **{class_grade}** | Muhula: **{term}**")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📸 1. Auto-Mark Karatasi",
    "📝 2. Digital Teaching Materials",
    "🔬 3. Virtual Lab & Digital Library",
    "📊 4. Performance & Weakness Analysis",
    "📄 5. Report Cards & Result Slip",
    "🏫 6. School Records & Inventory"
])

with tab1:
    st.subheader("📸 Automatic Grading Assistance (Kamera & Kupakia Karatasi)")
    c1, c2, c3 = st.columns(3)
    st_name = c1.text_input("Jina la Mwanafunzi:", key="am_name")
    st_subj = c2.text_input("Somo:", key="am_subj")
    max_mk = c3.number_input("Alama za Juu (Out of):", min_value=1, max_value=100, value=30)

    rubric_note = st.text_input("Mwongozo wa Kusahihisha / Marking Scheme (Si lazima):", key="am_rubric")
    img_mode = st.radio("Weka Karatasi:", ["📁 Pakia Picha (Gallery)", "📷 Piga Picha Sasa (Camera)"], horizontal=True)
    paper_img = st.file_uploader("Chagua picha ya karatasi:", type=["jpg", "jpeg", "png"], key="am_up") if img_mode == "📁 Pakia Picha (Gallery)" else st.camera_input("Piga picha karatasi:", key="am_cam")

    if paper_img is not None:
        st.image(paper_img, caption=f"Karatasi ya {st_name or 'Mwanafunzi'}", width=280)
        if st.button("⚡ AI Sahihisha Karatasi Hii & Hifadhi Alama", use_container_width=True):
            if not st_name.strip() or not st_subj.strip():
                st.warning("Tafadhali jaza Jina la Mwanafunzi na Somo kwanza.")
            else:
                with st.spinner("Google Gemini Vision inasoma mwandiko na kusahihisha..."):
                    g_prompt = (
                        f"You are an expert examiner for {country} ({class_grade}) grading {st_name}'s {st_subj} paper (out of {max_mk} marks). "
                        f"Teacher's Rubric/Notes: {rubric_note if rubric_note else 'Use official syllabus standards'}.\n"
                        "1. Transcribe the student's handwritten answers clearly.\n"
                        "2. Mark each point/question with ✅ or ❌, explaining why.\n"
                        "3. Identify the exact WEAK TOPIC/CONCEPT the student struggled with.\n"
                        f"4. At the very end, output these exact two lines for database recording:\nSCORE: <number out of {max_mk}>\nWEAK_TOPIC: <short topic name>"
                    )
                    res_text = grade_paper_image_with_gemini(paper_img.getvalue(), paper_img.type or "image/jpeg", g_prompt)
                    st.markdown(res_text)

                    m_score = re.search(r"SCORE:\s*(\d+(?:\.\d+)?)", res_text)
                    m_weak = re.search(r"WEAK_TOPIC:\s*(.+)", res_text)
                    awarded = float(m_score.group(1)) if m_score else 0.0
                    weak_t = m_weak.group(1).strip() if m_weak else "General Revision"

                    if m_score:
                        save_student_mark(teacher["code"], teacher["email"], teacher["name"], st_name, class_grade, st_subj, term, awarded, max_mk, weak_t)
                        st.success(f"✅ Alama zimehifadhiwa: **{st_name}** amepata **{awarded}/{max_mk}** (Mwalimu: *{teacher['name']}* | Udhaifu: *{weak_t}*).")
with tab2:
    st.subheader("📝 Digital Teaching Materials")
    mat_type = st.selectbox("Chagua Nyenzo ya Kufundishia:", [
        "Scheme of Work (Mpango wa Kazi wa Muhula)",
        "Lesson Plan (Mpango wa Somo wa Dakika 40)",
        "Comprehensive Lesson Notes (Notes Kamili za Kufundishia)",
        "Exam Paper + Marking Scheme (Mtihani Kamili na Majibu)"
    ])
    mat_topic = st.text_input("Andika Somo, Mada, na Maelezo:", key="t2_in")
    if st.button("🚀 Tengeneza Nyenzo za Mwalimu", use_container_width=True):
        if mat_topic.strip():
            with st.spinner("Google AI inaandaa nyenzo za kufundishia..."):
                out_mat = generate_teacher_ai(f"Create a complete, ready-to-use {mat_type} on: {mat_topic}", "Senior Curriculum Developer", country, country, class_grade)
                st.markdown(out_mat)
                st.download_button("📥 Pakua (.txt)", data=out_mat, file_name="Teaching_Material.txt")
                st.download_button(
                    "📄 Pakua Kama Word (.docx)",
                    data=make_docx_bytes(f"{mat_type}: {mat_topic}", out_mat),
                    file_name="Teaching_Material.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
        else:
            st.warning("Andika somo na mada kwanza.")

with tab3:
    st.subheader("🔬 Virtual Science Learning & AI Digital Library")
    v_topic = st.text_input("Andika Mada au Jaribio la Maabara:", key="t3_in")
    if st.button("🧪 Fungua Virtual Lab, Michoro & Notes", use_container_width=True):
        if v_topic.strip():
            with st.spinner("Inaandaa Virtual Lab, michoro, na video za majaribio..."):
                lab_prompt = (
                    f"Create a complete Virtual Science / Digital Library lesson on: {v_topic}. "
                    "Include: 1. Detailed Textbook Notes. 2. Virtual Lab Simulation Guide (Apparatus, Step-by-step Procedure, Expected Observations, Safety Precautions, and Conclusion). "
                    "3. Classroom Discussion Questions."
                )
                lab_out = generate_teacher_ai(lab_prompt, "Virtual Science Lab & Digital Library Specialist", country, country, class_grade)
                st.markdown(lab_out)
                st.download_button("📄 Pakua Virtual Lab & Notes (.docx)", data=make_docx_bytes(f"Virtual Lab: {v_topic}", lab_out), file_name="Virtual_Lab_Notes.docx")

                imgs = fetch_topic_diagrams(v_topic, max_imgs=3)
                if imgs:
                    st.markdown(f"#### 🖼️ Michoro & Vifaa vya Maabara ({v_topic})")
                    cols = st.columns(len(imgs))
                    for i, im in enumerate(imgs):
                        with cols[i]:
                            st.image(im["image"], caption=im.get("title", v_topic)[:45], use_container_width=True)

                st.markdown(f"#### 🎬 Video za Virtual Science Practical ({v_topic})")
                vids = fetch_youtube_virtual_labs(v_topic, max_vids=2)
                if vids:
                    v_cols = st.columns(len(vids))
                    for idx, (vt, vu) in enumerate(vids):
                        with v_cols[idx]:
                            st.caption(vt)
                            st.video(vu)
        else:
            st.warning("Andika mada au jaribio kwanza.")

with tab4:
    st.subheader("📊 Student Performance Analysis, Weakness Detection & Prediction")
    with st.expander("➕ Ingiza Alama za Mwanafunzi Kwa Mkono (Manual Entry)", expanded=False):
        with st.form("manual_mark_form"):
            mc1, mc2, mc3 = st.columns(3)
            m_st = mc1.text_input("Jina la Mwanafunzi:")
            m_sub = mc2.text_input("Somo:")
            m_wk = mc3.text_input("Mada Yenye Udhaifu (Weak Topic):")
            mc4, mc5 = st.columns(2)
            m_sc = mc4.number_input("Alama Alizopata:", min_value=0.0, max_value=100.0, value=65.0)
            m_mx = mc5.number_input("Alama za Juu:", min_value=1.0, max_value=100.0, value=100.0)
            if st.form_submit_button("💾 Hifadhi Alama"):
                if m_st.strip() and m_sub.strip():
                    save_student_mark(teacher["code"], teacher["email"], teacher["name"], m_st, class_grade, m_sub, term, m_sc, m_mx, m_wk)
                    st.success(f"Alama za {m_st} zimehifadhiwa chini ya mwalimu {teacher['name']}!")
                    st.rerun()

    rows = fetch_school_marks(teacher["code"], class_grade)
    if rows:
        st.markdown(f"#### 📋 Kumbukumbu za Matokeo — {class_grade} ({len(rows)} rekodi)")
        summary_lines = []
        for r_id, s_nm, c_gr, sub, trm, sc, mx, wk, t_nm, dt in rows:
            pct = round((float(sc) / float(mx)) * 100, 1)
            line = f"- {s_nm} | {sub} ({trm}): {sc}/{mx} ({pct}%) | Mwalimu: {t_nm} | Udhaifu: {wk}"
            st.write(line)
            summary_lines.append(line)

        if st.button("🧠 AI Chambu Matokeo, Tambua Udhaifu & Tabiri Mwelekeo", use_container_width=True):
            with st.spinner("AI inachambua takwimu za wanafunzi..."):
                an_prompt = (
                    f"Analyze the following verified student assessment records for {teacher['school']} ({country}, {class_grade}):\n"
                    + "\n".join(summary_lines[:40]) +
                    "\n\nProvide:\n1. Overall Class Mean & Subject Performance.\n"
                    "2. Weakness Detection: Specific subjects and topics where students underperformed.\n"
                    "3. Performance Prediction & Early Warning (include a clear caveat that predictions are early indicators to guide intervention).\n"
                    "4. Actionable Improvement Plan."
                )
                an_out = generate_teacher_ai(an_prompt, "Educational Data Analyst", country, country, class_grade)
                st.markdown(an_out)
                st.download_button("📄 Pakua Uchambuzi (.docx)", data=make_docx_bytes(f"Performance Analysis - {class_grade}", an_out), file_name="Performance_Analysis.docx")
    else:
        st.info("Bado hakuna alama zilizohifadhiwa kwa darasa hili.")
with tab5:
    st.subheader("📄 Official Student Report Cards & Class Result Slip (Position 1 → Last)")
    all_rows = fetch_school_marks(teacher["code"], class_grade)

    if all_rows:
        student_totals = {}
        for r in all_rows:
            s_nm = r[1]
            sc, mx = float(r[5]), float(r[6])
            pct = (sc / mx) * 100 if mx > 0 else 0
            if s_nm not in student_totals:
                student_totals[s_nm] = {"total_pct": 0.0, "count": 0, "total_raw": 0.0}
            student_totals[s_nm]["total_pct"] += pct
            student_totals[s_nm]["total_raw"] += sc
            student_totals[s_nm]["count"] += 1

        ranked_list = []
        for s_nm, d in student_totals.items():
            mean_pct = round(d["total_pct"] / d["count"], 1)
            ranked_list.append((s_nm, d["count"], round(d["total_raw"], 1), mean_pct))
        ranked_list.sort(key=lambda x: x[3], reverse=True)
        rep_mode = st.radio("Chagua Unachotaka:", [
            "🏆 Result Slip / Broadsheet (Nafasi ya 1 Mpaka ya Mwisho)",
            "📋 Report Card ya Mwanafunzi Mmoja (Pamoja na Majina ya Subject Teachers)"
        ], horizontal=True)

        if rep_mode == "🏆 Result Slip / Broadsheet (Nafasi ya 1 Mpaka ya Mwisho)":
            st.markdown(f"#### 🏆 Class Result Slip / Broadsheet — {class_grade} ({term})")

            # Kusanya masomo yote yaliyofanywa na mwalimu wa kila somo
            subject_teachers = {}
            student_sub_scores = {}
            for r in all_rows:
                s_nm, sub_nm, sc, mx, t_nm = r[1], r[3].strip(), float(r[5]), float(r[6]), r[8]
                subject_teachers[sub_nm] = t_nm
                if s_nm not in student_sub_scores:
                    student_sub_scores[s_nm] = {}
                student_sub_scores[s_nm][sub_nm] = f"{round(sc, 1)}/{round(mx, 1)}"

            # Onyesha orodha ya masomo na walimu wao juu ya jedwali
            st.info("**Masomo & Walimu Husika (Subjects & Subject Teachers):** " + " | ".join([f"**{sub}**: *{tch}*" for sub, tch in subject_teachers.items()]))

            slip_table = []
            for idx_pos, (s_nm, sub_cnt, tot_raw, m_pct) in enumerate(ranked_list, start=1):
                grade_lbl = "A" if m_pct >= 80 else "B" if m_pct >= 70 else "C" if m_pct >= 60 else "D" if m_pct >= 50 else "E"
                row_dict = {
                    "Position": f"{idx_pos} / {len(ranked_list)}",
                    "Student Name": s_nm,
                }
                for sub_nm, tch_nm in subject_teachers.items():
                    col_header = f"{sub_nm} ({tch_nm})"
                    row_dict[col_header] = student_sub_scores.get(s_nm, {}).get(sub_nm, "-")

                row_dict["Total Marks"] = tot_raw
                row_dict["Mean (%)"] = f"{m_pct}%"
                row_dict["Mean Grade"] = grade_lbl
                slip_table.append(row_dict)

            st.table(slip_table)

            slip_lines = []
            for row in slip_table:
                parts = [f"{k}: {v}" for k, v in row.items()]
                slip_lines.append(" | ".join(parts))

            st.download_button(
                f"📄 Pakua Class Result Slip ya {class_grade} (.docx)",
                data=make_docx_bytes(f"Official Class Result Slip - {class_grade} ({term})", "\n".join(slip_lines)),
                file_name=f"{class_grade.replace(' ', '_')}_Result_Slip.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
        else:
            students = [x[0] for x in ranked_list]
            sel_student = st.selectbox("Chagua Mwanafunzi:", students)
            class_teacher_name = st.text_input("Jina la Mwalimu wa Darasa (Class Teacher):", value=teacher["name"])

            if st.button("📝 Tengeneza Official Report Card ya Mwanafunzi", use_container_width=True):
                st_records = [r for r in all_rows if r[1] == sel_student]
                pos_index = next((i + 1 for i, x in enumerate(ranked_list) if x[0] == sel_student), 1)
                mean_score = next((x[3] for x in ranked_list if x[0] == sel_student), 0.0)

                adm_found = "N/A"
                conn = get_db()
                if conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT adm_no FROM school_students WHERE school_code = %s AND full_name ILIKE %s LIMIT 1", (teacher["code"], sel_student))
                        r_adm = cur.fetchone()
                        if r_adm:
                            adm_found = r_adm[0]
                    conn.close()

                rec_lines = []
                for r in st_records:
                    sub_name, sc, mx, wk, subj_teacher = r[3], float(r[5]), float(r[6]), r[7], r[8]
                    pct = round((sc / mx) * 100, 1)
                    rec_lines.append(f"- Subject: {sub_name} | Score: {sc}/{mx} ({pct}%) | Subject Teacher: {subj_teacher} | Weak Topic: {wk}")

                with st.spinner(f"Inaandaa Official Report Card ya {sel_student}..."):
                    rep_prompt = (
                        f"Generate an official Student Academic Report Card for {teacher['school']} ({country}, {class_grade}, {term}).\n"
                        f"Student Name: {sel_student}\n"
                        f"Admission No: {adm_found}\n"
                        f"Class Position: {pos_index} out of {len(ranked_list)}\n"
                        f"Overall Mean Score: {mean_score}%\n"
                        f"Class Teacher: {class_teacher_name}\n\n"
                        f"VERIFIED SUBJECTS & REAL SUBJECT TEACHERS (STRICT RULE: DO NOT INVENT ANY TEACHER NAMES — USE ONLY THESE EXACT NAMES):\n"
                        + "\n".join(rec_lines) +
                        "\n\nFormat as a formal school report card with:\n"
                        "1. School & Student Header (Name, Adm No, Class, Term, Mean Score, Class Position).\n"
                        "2. Markdown Table with columns: Subject | Marks | Percentage | Grade | Subject Teacher | Subject Comment.\n"
                        f"3. Class Teacher's Overall Remarks (signed by {class_teacher_name}) & Principal's Signature Line."
                    )
                    rep_out = generate_teacher_ai(rep_prompt, "School Registrar & Academic Dean", country, country, class_grade)
                    st.markdown(rep_out)
                    st.download_button(
                        f"📄 Pakua Report Card ya {sel_student} (.docx)",
                        data=make_docx_bytes(f"Official Report Card - {sel_student}", rep_out),
                        file_name=f"{sel_student.replace(' ', '_')}_Report_Card.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    )
    else:
        st.info("Weka alama za wanafunzi kwenye Tab ya 1 au Tab ya 4 kwanza ili kutengeneza Report Cards na Result Slip.")
with tab6:
    st.subheader("🏫 Unified School Information, Fees & Inventory Management")
    m_sec1, m_sec2, m_sec3, m_sec4, m_sec5 = st.tabs([
        "👨‍🎓 Wanafunzi & Ada (Kwa Darasa)",
        "🗓️ Mahudhurio (Attendance)",
        "💰 Sasisha Malipo ya Ada",
        "📦 Vitu Vipya & Mali za Shule",
        "🔐 Usalama & Ripoti Kuu"
    ])

    with m_sec1:
        with st.form("enroll_student_form"):
            sc1, sc2 = st.columns(2)
            s_adm = sc1.text_input("Namba ya Usajili (Admission No):")
            s_fullname = sc2.text_input("Jina Kamili la Mwanafunzi:")
            sc3, sc4 = st.columns(2)
            s_parent = sc3.text_input("Namba ya Simu ya Mzazi / Mlezi:")
            s_fee_bill = sc4.number_input("Ada ya Muhula (Fee Billed):", min_value=0.0, value=0.0)
            if st.form_submit_button("💾 Hifadhi Rekodi ya Mwanafunzi", use_container_width=True):
                if s_adm.strip() and s_fullname.strip():
                    conn = get_db()
                    if conn:
                        try:
                            with conn.cursor() as cur:
                                cur.execute(
                                    "INSERT INTO school_students (school_code, adm_no, full_name, class_grade, parent_phone, fee_billed) VALUES (%s, %s, %s, %s, %s, %s)",
                                    (teacher["code"], s_adm.strip().upper(), s_fullname.strip(), class_grade, s_parent.strip(), float(s_fee_bill))
                                )
                            conn.commit()
                            conn.close()
                            st.success(f"Rekodi ya {s_fullname} ({s_adm.upper()}) imehifadhiwa chini ya {class_grade}.")
                        except Exception:
                            conn.close()
                            st.error("Namba hii ya usajili tayari ipo shuleni.")
                else:
                    st.warning("Jaza Namba ya Usajili na Jina Kamili la Mwanafunzi.")

        search_q = st.text_input("🔎 Tafuta Mwanafunzi (Andika Jina au Admission No):", key="search_st_db")
        conn = get_db()
        if conn:
            with conn.cursor() as cur:
                if search_q.strip():
                    like_q = f"%{search_q.strip()}%"
                    cur.execute(
                        "SELECT adm_no, full_name, class_grade, parent_phone, fee_billed, fee_paid FROM school_students WHERE school_code = %s AND (full_name ILIKE %s OR adm_no ILIKE %s) ORDER BY class_grade ASC, adm_no ASC",
                        (teacher["code"], like_q, like_q)
                    )
                else:
                    cur.execute(
                        "SELECT adm_no, full_name, class_grade, parent_phone, fee_billed, fee_paid FROM school_students WHERE school_code = %s AND class_grade = %s ORDER BY adm_no ASC",
                        (teacher["code"], class_grade)
                    )
                st_list = cur.fetchall()
            conn.close()

            st.markdown(f"#### 📋 Orodha ya Wanafunzi & Ada — {class_grade}")
            if st_list:
                fee_table = []
                for adm, fnm, cgr, phn, fb, fp in st_list:
                    fee_table.append({
                        "Adm No": adm,
                        "Student Name": fnm,
                        "Class": cgr,
                        "Parent Phone": phn or "-",
                        "School Fees": float(fb),
                        "Paid": float(fp),
                        "Balance": float(fb) - float(fp)
                    })
                st.table(fee_table)
            else:
                st.info("Hakuna rekodi za wanafunzi kwa darasa hili.")

    with m_sec2:
        conn = get_db()
        class_students = []
        if conn:
            with conn.cursor() as cur:
                cur.execute("SELECT adm_no, full_name FROM school_students WHERE school_code = %s AND class_grade = %s ORDER BY adm_no ASC", (teacher["code"], class_grade))
                class_students = cur.fetchall()
            conn.close()

        if class_students:
            with st.form("att_form"):
                st.write(f"Weka Mahudhurio ya Leo — **{class_grade}**")
                att_choices = {}
                for adm, fnm in class_students:
                    att_choices[adm] = (fnm, st.selectbox(f"{adm} — {fnm}", ["Present (Yupo)", "Absent (Hayupo)", "Excused (Ana Ruhusa)"], key=f"att_{adm}"))
                if st.form_submit_button("✅ Hifadhi Mahudhurio ya Leo", use_container_width=True):
                    conn = get_db()
                    if conn:
                        with conn.cursor() as cur:
                            for adm, (fnm, status_val) in att_choices.items():
                                cur.execute(
                                    "INSERT INTO school_attendance (school_code, adm_no, student_name, class_grade, status, recorded_by) VALUES (%s, %s, %s, %s, %s, %s)",
                                    (teacher["code"], adm, fnm, class_grade, status_val, teacher["name"])
                                )
                        conn.commit()
                        conn.close()
                        st.success("Mahudhurio ya leo yamehifadhiwa.")
        else:
            st.info("Sajili wanafunzi wa darasa hili kwanza.")

    with m_sec3:
        st.markdown(f"#### 💰 Ufuatiliaji wa Ada za Darasa — {class_grade} (Class Teacher & Admin View)")
        conn = get_db()
        if conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT adm_no, full_name, fee_billed, fee_paid FROM school_students WHERE school_code = %s AND class_grade = %s ORDER BY adm_no ASC",
                    (teacher["code"], class_grade)
                )
                class_fees = cur.fetchall()
            conn.close()

            if class_fees:
                c_fee_rows = []
                tot_c_bill, tot_c_paid = 0.0, 0.0
                for adm, fnm, fb, fp in class_fees:
                    fb_f, fp_f = float(fb), float(fp)
                    bal_f = fb_f - fp_f
                    tot_c_bill += fb_f
                    tot_c_paid += fp_f
                    status_txt = "✅ Amemaliza (Cleared)" if bal_f <= 0 else f"⚠️ Ana Deni ({bal_f})"
                    c_fee_rows.append({
                        "Adm No": adm,
                        "Student Name": fnm,
                        "School Fees": fb_f,
                        "Paid": fp_f,
                        "Balance": bal_f,
                        "Status": status_txt
                    })
                st.table(c_fee_rows)
                st.caption(f"Jumla ya Ada Darasani ({class_grade}): Iliyopangwa = **{tot_c_bill}** | Iliyolipwa = **{tot_c_paid}** | Salio/Deni = **{tot_c_bill - tot_c_paid}**")
            else:
                st.info("Hakuna wanafunzi waliosajiliwa kwenye darasa hili bado.")

        st.divider()
        if "Principal" in teacher["role"] or "Head" in teacher["role"]:
            st.markdown("#### 🏛️ Ofisi ya Mkuu wa Shule (Principal / HOD): Malipo ya Ada & Bajeti Zote za Shule")
            with st.form("fee_update_form"):
                fc1, fc2 = st.columns(2)
                f_adm = fc1.text_input("Namba ya Usajili ya Mwanafunzi (Admission No):")
                f_amount = fc2.number_input("Kiasi cha Ada Kilicholipwa Sasa:", min_value=0.0, value=0.0)
                if st.form_submit_button("💳 Sasisha Malipo ya Ada", use_container_width=True):
                    if f_adm.strip():
                        conn = get_db()
                        if conn:
                            with conn.cursor() as cur:
                                cur.execute(
                                    "UPDATE school_students SET fee_paid = fee_paid + %s WHERE school_code = %s AND adm_no = %s",
                                    (float(f_amount), teacher["code"], f_adm.strip().upper())
                                )
                                updated = cur.rowcount
                            conn.commit()
                            conn.close()
                            if updated:
                                st.success(f"Malipo ya {f_amount} yameongezwa kwa {f_adm.upper()}.")
                                st.rerun()
                            else:
                                st.error("Namba ya usajili haijapatikana shuleni.")

            st.markdown("#### 📊 Mpangilio wa Bajeti Zote za Shule (School Budgets & Vote Heads)")
            with st.form("budget_form"):
                bc1, bc2, bc3 = st.columns(3)
                b_head = bc1.selectbox("Kipengele cha Bajeti (Vote Head):", [
                    "School Fees Revenue (Mapato ya Ada)",
                    "Food & Boarding (Chakula & Bweni)",
                    "Books, Lab & ICT (Vitabu & Maabara)",
                    "Staff Salaries & Wages (Mishahara)",
                    "Maintenance & Utilities (Umeme, Maji & Ukarabati)",
                    "Co-Curricular & Transport (Michezo & Usafiri)"
                ])
                b_alloc = bc2.number_input("Bajeti Iliyopangwa (Allocated):", min_value=0.0, value=0.0)
                b_spent = bc3.number_input("Kiasi Kilichotumika (Spent):", min_value=0.0, value=0.0)
                if st.form_submit_button("💾 Hifadhi / Sasisha Bajeti ya Shule", use_container_width=True):
                    conn = get_db()
                    if conn:
                        with conn.cursor() as cur:
                            cur.execute(
                                "INSERT INTO school_budgets (school_code, vote_head, allocated_amount, spent_amount, term, updated_by) VALUES (%s, %s, %s, %s, %s, %s)",
                                (teacher["code"], b_head, float(b_alloc), float(b_spent), term, teacher["name"])
                            )
                        conn.commit()
                        conn.close()
                        st.success(f"Bajeti ya '{b_head}' imehifadhiwa.")
                        st.rerun()

            conn = get_db()
            if conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT vote_head, allocated_amount, spent_amount, term, updated_by FROM school_budgets WHERE school_code = %s ORDER BY id DESC", (teacher["code"],))
                    b_rows = cur.fetchall()
                conn.close()
                if b_rows:
                    b_table = []
                    for vh, al, sp, trm, upb in b_rows:
                        b_table.append({
                            "Vote Head (Bajeti)": vh,
                            "Allocated": float(al),
                            "Spent": float(sp),
                            "Balance": float(al) - float(sp),
                            "Term": trm,
                            "Updated By": upb
                        })
                    st.table(b_table)
        else:
            st.info("🔒 Sasisho la malipo ya ada na bajeti kuu za shule (Food, Salaries, Maintenance) linasimamiwa na Principal / HOD pekee.")
    with m_sec4:
        st.markdown("#### 📦 Usajili wa Vitu Vipya & Mali za Shule (School Inventory)")
        with st.form("inv_form"):
            ic1, ic2, ic3 = st.columns(3)
            i_name = ic1.text_input("Jina la Kifaa / Kitu Kipya:")
            i_cat = ic2.selectbox("Aina (Category):", ["Vitabu (Books)", "Vifaa vya Maabara (Lab)", "ICT / Kompyuta", "Samani & Miundombinu", "Chakula & Bohari"])
            i_qty = ic3.number_input("Idadi (Quantity):", min_value=1, value=1)
            if st.form_submit_button("💾 Hifadhi Kwenye Rekodi za Shule", use_container_width=True):
                if i_name.strip():
                    conn = get_db()
                    if conn:
                        with conn.cursor() as cur:
                            cur.execute(
                                "INSERT INTO school_inventory (school_code, item_name, category, quantity, recorded_by) VALUES (%s, %s, %s, %s, %s)",
                                (teacher["code"], i_name.strip(), i_cat, int(i_qty), teacher["name"])
                            )
                        conn.commit()
                        conn.close()
                        st.success(f"Kifaa kipya '{i_name}' ({i_qty}) kimehifadhiwa.")
                        st.rerun()

        conn = get_db()
        if conn:
            with conn.cursor() as cur:
                cur.execute("SELECT item_name, category, quantity, recorded_by, created_at FROM school_inventory WHERE school_code = %s ORDER BY id DESC", (teacher["code"],))
                inv_rows = cur.fetchall()
            conn.close()
            if inv_rows:
                st.table([{"Kifaa Kipya": r[0], "Aina": r[1], "Idadi": r[2], "Aliyepokea": r[3], "Tarehe": str(r[4])[:10]} for r in inv_rows])

    with m_sec5:
        st.markdown("#### 🔐 Usalama wa Taarifa & Ripoti Kuu ya Uongozi")
        st.write(f"- **School Isolation Code:** `{teacher['code']}`")
        st.write(f"- **Kiwango cha Ruhusa:** `{teacher['role']}`")

        if st.button("📑 Tengeneza Ripoti Kuu ya Uongozi wa Shule", use_container_width=True):
            conn = get_db()
            st_count, tr_count, att_count, inv_count = 0, 0, 0, 0
            total_billed, total_paid = 0.0, 0.0
            if conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*), COALESCE(SUM(fee_billed),0), COALESCE(SUM(fee_paid),0) FROM school_students WHERE school_code = %s", (teacher["code"],))
                    st_count, total_billed, total_paid = cur.fetchone()
                    cur.execute("SELECT COUNT(*) FROM teacher_users WHERE school_code = %s", (teacher["code"],))
                    tr_count = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM school_attendance WHERE school_code = %s", (teacher["code"],))
                    att_count = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM school_inventory WHERE school_code = %s", (teacher["code"],))
                    inv_count = cur.fetchone()[0]
                conn.close()

            marks_data = fetch_school_marks(teacher["code"], "All Classes")
            exec_prompt = (
                f"Generate an official Executive School Management Report for {teacher['school']} ({country}, {term}).\n"
                f"Verified School Database Metrics:\n"
                f"- Total Enrolled Students: {st_count}\n"
                f"- Registered Teaching Staff: {tr_count}\n"
                f"- Attendance Logs Recorded: {att_count}\n"
                f"- New Inventory Items Recorded: {inv_count}\n"
                f"- Total Fees Billed: {total_billed} | Total Fees Collected: {total_paid} | Balance: {float(total_billed) - float(total_paid)}\n"
                f"- Total Academic Assessment Records: {len(marks_data)}\n\n"
                "Provide a comprehensive administrative summary covering Enrollment, Fees, Inventory, and Academic Performance."
            )
            with st.spinner("Inaandaa ripoti ya uongozi wa shule..."):
                exec_out = generate_teacher_ai(exec_prompt, "School Principal & Education Management Consultant", country, country, "All School Levels")
                st.markdown(exec_out)
                st.download_button(
                    "📄 Pakua Ripoti ya Uongozi (.docx)",
                    data=make_docx_bytes(f"Executive School Report - {teacher['school']}", exec_out),
                    file_name="Executive_School_Report.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                )
        
                        
    
            
                            
