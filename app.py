import streamlit as st
from groq import Groq
import pandas as pd
from PIL import Image
import io, base64, json, sqlite3, hashlib, os, re

st.set_page_config(page_title="AI Brain Teachers — Global Role-Aware Educator Co-Pilot", page_icon="👩‍🏫", layout="wide")
def get_teacher_bg():
    if os.path.exists("file_000000004bf48210942a39d7a4863892.png"):
        with open("file_000000004bf48210942a39d7a4863892.png", "rb") as f:
            b64_img = base64.b64encode(f.read()).decode("utf-8")
        return f"""
        [data-testid="stAppViewContainer"], .stApp {{
            background-image: linear-gradient(rgba(7, 11, 20, 0.30), rgba(15, 23, 42, 0.38)),
                              url("data:image/png;base64,{b64_img}") !important;
            background-size: cover !important;
            background-position: center !important;
            background-attachment: fixed !important;
        }}
        """
    return """
    [data-testid="stAppViewContainer"], .stApp {
        background: radial-gradient(circle at top right, #1E1B4B 0%, #0F172A 45%, #050811 100%) !important;
    }
    """

st.markdown(f"""
<style>
{get_teacher_bg()}
[data-testid="stHeader"] {{ background: rgba(0,0,0,0) !important; }}
[data-testid="stMainBlockContainer"] {{
    background: rgba(15, 23, 42, 0.84);
    backdrop-filter: blur(6px);
    border-radius: 20px;
    padding: 1.8rem;
    margin-top: 1rem;
    border: 1px solid rgba(56, 189, 248, 0.55);
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65);
}}
h1, h2, h3, label, p, li, td, th {{ color: #F8FAFC !important; text-shadow: 0 1px 3px rgba(0,0,0,0.9); }}
h1, h2 {{
    background: linear-gradient(90deg, #38BDF8, #34D399, #FBBF24);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    text-shadow: none !important;
    font-weight: 800 !important;
}}
div.stButton > button {{
    background: linear-gradient(135deg, #0284C7 0%, #059669 50%, #4F46E5 100%);
    color: #FFFFFF !important;
    border: 1px solid rgba(255, 255, 255, 0.25);
    border-radius: 14px;
    font-weight: 700;
}}
.role-card {{
    background: rgba(15, 23, 42, 0.90);
    border: 1px solid rgba(52, 211, 153, 0.5);
    border-left: 5px solid #34D399;
    border-radius: 16px;
    padding: 16px 20px;
    margin-bottom: 14px;
}}
</style>
""", unsafe_allow_html=True)
client = Groq(api_key=st.secrets["GROQ_API_KEY"])

def process_avatar(uploaded_file):
    if uploaded_file is None:
        return ""
    uploaded_file.seek(0)
    img = Image.open(uploaded_file).convert("RGB")
    img.thumbnail((220, 220))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def img_to_b64(uploaded_file):
    uploaded_file.seek(0)
    img = Image.open(uploaded_file).convert("RGB")
    img.thumbnail((1100, 1100))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def init_db():
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS educators (login_id TEXT PRIMARY KEY, full_name TEXT, school_name TEXT, subject_area TEXT, password_hash TEXT, pin_hash TEXT, avatar_b64 TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS saved_work (id INTEGER PRIMARY KEY AUTOINCREMENT, login_id TEXT, work_title TEXT, content_text TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS record_of_work (id INTEGER PRIMARY KEY AUTOINCREMENT, login_id TEXT, lesson_date TEXT, subject TEXT, topic_taught TEXT, remarks TEXT)")
    conn.commit()
    conn.close()

def hash_val(val):
    return hashlib.sha256(val.strip().encode("utf-8")).hexdigest()

def register_educator(lid, fname, sname, subj, pw, pin, av_b64):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    try:
        c.execute("INSERT INTO educators VALUES (?, ?, ?, ?, ?, ?, ?)", (lid.lower().strip(), fname.strip(), sname.strip(), subj.strip(), hash_val(pw), hash_val(pin), av_b64))
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False

def login_educator(lid, pw):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("SELECT full_name, school_name, subject_area, avatar_b64 FROM educators WHERE login_id=? AND password_hash=?", (lid.lower().strip(), hash_val(pw)))
    row = c.fetchone()
    conn.close()
    return row

def reset_educator_pw(lid, pin, new_pw):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("SELECT login_id FROM educators WHERE login_id=? AND pin_hash=?", (lid.lower().strip(), hash_val(pin)))
    if c.fetchone():
        c.execute("UPDATE educators SET password_hash=? WHERE login_id=?", (hash_val(new_pw), lid.lower().strip()))
        conn.commit()
        conn.close()
        return True
    conn.close()
    return False

def save_teacher_work(lid, title, text_body):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("INSERT INTO saved_work (login_id, work_title, content_text) VALUES (?, ?, ?)", (lid, title, text_body))
    conn.commit()
    conn.close()

def get_teacher_work(lid):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("SELECT id, work_title, content_text FROM saved_work WHERE login_id=? ORDER BY id DESC", (lid,))
    rows = c.fetchall()
    conn.close()
    return rows

def delete_teacher_work(wid, lid):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("DELETE FROM saved_work WHERE id=? AND login_id=?", (wid, lid))
    conn.commit()
    conn.close()

def log_record_of_work(lid, ldate, subj, topic, rem):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("INSERT INTO record_of_work (login_id, lesson_date, subject, topic_taught, remarks) VALUES (?, ?, ?, ?, ?)", (lid, ldate, subj, topic, rem))
    conn.commit()
    conn.close()

def get_records_of_work(lid):
    conn = sqlite3.connect("ai_brain_teachers.db")
    c = conn.cursor()
    c.execute("SELECT lesson_date, subject, topic_taught, remarks FROM record_of_work WHERE login_id=? ORDER BY id DESC", (lid,))
    rows = c.fetchall()
    conn.close()
    return rows

init_db()

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    st.title("👩‍🏫 AI Brain Teachers — Global Role-Aware Educator Co-Pilot")
    st.caption("Ingia na Email au Simu • Msaidizi wa Walimu Kuanzia Primary Hadi University")
    t_in, t_up, t_fp = st.tabs(["🔑 Ingia (Login)", "📝 Jisajili Mpya (Sign Up)", "🔄 Forgot Password"])

    with t_in:
        l_id = st.text_input("📧 Email au Namba ya Simu:", key="l_id")
        l_pw = st.text_input("🔒 Password:", type="password", key="l_pw")
        if st.button("🚀 Ingia Kwenye Darasa Lako", use_container_width=True):
            u = login_educator(l_id, l_pw)
            if u:
                st.session_state.logged_in = True
                st.session_state.login_id = l_id.lower().strip()
                st.session_state.full_name = u[0]
                st.session_state.school_name = u[1]
                st.session_state.subject_area = u[2]
                st.session_state.avatar_b64 = u[3]
                st.rerun()
            else:
                st.error("❌ Email/Simu au Password si sahihi.")

    with t_up:
        r_nm = st.text_input("👨‍🏫 Jina Kamili la Mwalimu / Lecturer:")
        r_sc = st.text_input("🏫 Jina la Shule / Chuo:")
        r_sb = st.text_input("📘 Masomo Unayofundisha:")
        r_id = st.text_input("📧 Email au Namba ya Simu:")
        r_pw = st.text_input("🔒 Weka Password:", type="password")
        r_pn = st.text_input("🛡️ Weka 4-Digit Recovery PIN:", max_chars=6)
        r_av = st.file_uploader("📸 Optional: Picha Yako:", type=["jpg", "jpeg", "png", "webp"])
        if st.button("✅ Fungua Akaunti ya Mwalimu", use_container_width=True):
            if r_nm and r_sc and r_id and len(r_pw) >= 4 and len(r_pn) >= 4:
                if register_educator(r_id, r_nm, r_sc, r_sb or "General", r_pw, r_pn, process_avatar(r_av)):
                    st.success("🎉 Akaunti imeundwa! Ingia sasa kwenye 'Ingia (Login)'.")
                else:
                    st.warning("⚠️ Akaunti hiyo tayari ipo.")
            else:
                st.warning("⚠️ Jaza sehemu zote muhimu.")

    with t_fp:
        f_id = st.text_input("📧 Email au Namba Yako:", key="f_id")
        f_pn = st.text_input("🛡️ Recovery PIN Yako:", type="password", key="f_pn")
        f_np = st.text_input("🔑 Password Mpya:", type="password", key="f_np")
        if st.button("🔄 Badilisha Password", use_container_width=True):
            if f_id and f_pn and len(f_np) >= 4 and reset_educator_pw(f_id, f_pn, f_np):
                st.success("✅ Password imebadilishwa!")
            else:
                st.error("❌ Taarifa si sahihi.")
    st.stop()
h1, h2, h3 = st.columns([1, 4, 1])
with h1:
    if st.session_state.get("avatar_b64"):
        st.image(base64.b64decode(st.session_state.avatar_b64), width=80)
    else:
        st.markdown("### 👨‍🏫")
with h2:
    st.markdown(f"""
    <div class="role-card">
        <h3 style="margin:0;">🏫 {st.session_state.school_name}</h3>
        <p style="margin:4px 0 0 0; color:#A7F3D0 !important;">👤 <b>{st.session_state.full_name}</b> • 📘 {st.session_state.subject_area} • 🧠 First-Principles Educator AI</p>
    </div>
    """, unsafe_allow_html=True)
with h3:
    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.logged_in = False
        st.rerun()

g1, g2, g3, g4 = st.columns(4)
with g1:
    country = st.selectbox("🌍 Nchi / Mtaala:", ["🇰🇪 Kenya (KICD / CBC / KNEC)", "🇺🇬 Uganda (NCDC / UNEB)", "🇹🇿 Tanzania (TIE / NECTA)", "🇳🇬 Nigeria (NERDC / WAEC)", "🇿🇦 South Africa (CAPS / DBE)", "🇬🇧 UK (National Curriculum)", "🇺🇸 USA (Common Core / AP)", "🇨🇳 China (MOE National)", "🇮🇳 India (NCERT / CBSE)", "🇨🇦 Canada (Provincial)"])
with g2:
    edu_level = st.selectbox("🎓 Ngazi ya Shule:", ["1. Primary School", "2. Junior Secondary", "3. High School", "4. TVET / Technical College", "5. University"])
with g3:
    teacher_role = st.selectbox("🎖️ Cheo / Wadhifa Wako:", [
        "Subject Teacher / Tutor",
        "Class Teacher",
        "Senior Teacher",
        "Head of Department (HoD)",
        "Teacher on Duty (ToD)",
        "Deputy Principal / Principal / Dean",
        "University Lecturer / Professor"
    ])
with g4:
    lang_map = {
        "🇰🇪🇹🇿 Kiswahili": ("sw", "sw-KE"),
        "🌍 English": ("en", "en-GB"),
        "🇺🇬 Luganda": ("en", "en-UG"),
        "🇳🇬 Hausa": ("ha", "ha-NG"),
        "🇳🇬 Yorùbá": ("yo", "yo-NG"),
        "🇳🇬 Igbo": ("ig", "ig-NG"),
        "🇿🇦 isiZulu": ("zu", "zu-ZA"),
        "🇿🇦 Afrikaans": ("af", "af-ZA"),
        "🇨🇦 Français": ("fr", "fr-FR"),
        "🇨🇳 普通话 (Chinese)": ("zh", "zh-CN"),
        "🇮🇳 हिन्दी (Hindi)": ("hi", "hi-IN"),
        "🇸🇦 العربية (Arabic)": ("ar", "ar-SA"),
        "🇪🇸 Español": ("es", "es-ES")
    }
    pref_lang = st.selectbox("🗣️ Lugha Yako:", list(lang_map.keys()))

whisper_iso, tts_locale = lang_map[pref_lang]

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📋 1. Kazi za Cheo Chako",
    "🧠 2. Pre-Class AI & Snap-Solve",
    "📚 3. Lesson Prep & Next Lesson",
    "🎬 4. Auto Teaching Videos",
    "🚀 5. Jifunze Ujuzi Mpya",
    "🗂️ 6. Kazi Zangu & Record of Work"
])

with tab1:
    st.subheader(f"📋 Kituo cha Kazi: {teacher_role} ({country} — {edu_level})")
    st.caption("AI inajua kazi zote za cheo chako na inahifadhi hatua zako ili uendelee pale ulipoachia.")

    if "active_duty_doc" not in st.session_state:
        st.session_state.active_duty_doc = ""
    if "active_duty_title" not in st.session_state:
        st.session_state.active_duty_title = f"{teacher_role} - {country}"

    duty_task = st.text_area("✍️ Andika kazi unayotaka AI ikufanyie au iongeze kwenye kazi yako iliyopo:", height=85)
    if st.button(f"⚡ Tekeleza / Endeleza Kazi ya {teacher_role}", use_container_width=True):
        prev_context = f"\n\nEXISTING SAVED WORK TO CONTINUE FROM:\n{st.session_state.active_duty_doc}" if st.session_state.active_duty_doc else ""
        role_prompt = f"""
        You are an expert School Operations & Governance AI executing the real duties of a **{teacher_role}** at {st.session_state.school_name} in {country} ({edu_level}).
        Educator: {st.session_state.full_name} | Subject Area: {st.session_state.subject_area} | Language: {pref_lang}.
        Task Request: "{duty_task if duty_task.strip() else f'Execute complete daily/weekly operational duties, official registers, reports, and templates required of a {teacher_role} in {country}.'}"
        {prev_context}

        RULES:
        1. Act directly as an expert assistant performing the exact administrative and academic tasks of a **{teacher_role}** in {country} (e.g., for Class Teacher: attendance tracking, student welfare/discipline logs, parent communication, class academic tracking; for Senior Teacher: teacher mentorship, quality assurance, lesson observation; for HoD: syllabus coverage audits, departmental exams & requisitions; for ToD: weekly school duty reports).
        2. If existing work is provided above, seamlessly continue, update, or expand from where the teacher left off without losing previous progress.
        3. Respond fluently in **{pref_lang}**.
        """
        with st.spinner(f"AI inafanya kazi ya {teacher_role}..."):
            rr = client.chat.completions.create(model="openai/gpt-oss-120b", messages=[{"role": "user", "content": role_prompt}], temperature=0.2, max_tokens=2400)
            st.session_state.active_duty_doc = rr.choices[0].message.content
            save_teacher_work(st.session_state.login_id, f"📋 [{teacher_role}] {duty_task[:30] or country}", st.session_state.active_duty_doc)
            st.success("✅ Kazi imetekelezwa na kuhifadhiwa! Unaweza kurudi muda wowote na kuendelea pale ulipoachia.")

    if st.session_state.active_duty_doc:
        st.markdown("---")
        st.markdown(st.session_state.active_duty_doc)
        c_dl, c_clr = st.columns(2)
        with c_dl:
            st.download_button("🖨️ Pakua Kazi Hii (.TXT)", data=st.session_state.active_duty_doc.encode("utf-8"), file_name=f"{teacher_role.replace(' ','_')}_Work.txt", mime="text/plain", use_container_width=True)
        with c_clr:
            if st.button("🆕 Anza Kazi Mpya Safi", use_container_width=True):
                st.session_state.active_duty_doc = ""
                st.rerun()
with tab2:
    st.subheader("🧠 Pre-Class AI Coach, Sauti & Snap-Solve (Piga Picha Kazi Yoyote)")
    st.caption("Uliza swali gumu kabla ya kuingia darasani, zungumza kwa sauti, au pakia picha ya swali/kazi yoyote AI ikutatue hatua kwa hatua.")

    if "coach_history" not in st.session_state:
        st.session_state.coach_history = []

    snap_photo = st.file_uploader("📸 Piga / Pakia Picha ya Swali, Kitabu, au Kazi Yoyote:", type=["jpg", "jpeg", "png", "webp"])
    if snap_photo and st.button("🔍 Tatua Kazi Iliyo Kwenye Picha Hatua Kwa Hatua", use_container_width=True):
        b64_work = img_to_b64(snap_photo)
        vis_prompt = f"""
        You are a master educator and subject specialist assisting {st.session_state.full_name} ({teacher_role}, {country} - {edu_level}, Subject: {st.session_state.subject_area}) before class.
        Preferred Language: {pref_lang}.
        Examine the uploaded image carefully:
        1. Transcribe/identify the exact problem, diagram, or task shown.
        2. Solve it step-by-step from first principles with 100% accuracy.
        3. Explain clearly how the teacher can present and simplify this concept to students in class, including common student mistakes to watch out for.
        Respond in {pref_lang}.
        """
        with st.spinner("👁️ AI inasoma picha na kutatua kazi hatua kwa hatua..."):
            for m_id in ["meta-llama/llama-4-scout-17b-16e-instruct", "qwen/qwen3.8-27b", "meta-llama/llama-4-maverick-17b-128e-instruct"]:
                try:
                    vr = client.chat.completions.create(
                        model=m_id,
                        messages=[{"role": "user", "content": [{"type": "text", "text": vis_prompt}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_work}"}}]}],
                        temperature=0.2, max_tokens=1800
                    )
                    sol_txt = vr.choices[0].message.content
                    st.session_state.coach_history.append({"role": "assistant", "content": f"**📸 Suluhisho la Picha:**\n\n{sol_txt}"})
                    save_teacher_work(st.session_state.login_id, f"📸 [Snap-Solve] {st.session_state.subject_area}", sol_txt)
                    break
                except Exception:
                    continue

    vc1, vc2 = st.columns([3, 1])
    with vc1:
        voice_clip = st.audio_input(f"🎤 Zungumza na AI kabla ya kipindi ({pref_lang}):")
    with vc2:
        st.write("")
        if st.button("🗑️ Futa Chat", use_container_width=True):
            st.session_state.coach_history = []
            st.rerun()

    q_input = st.chat_input(f"Uliza swali lolote la somo lako kabla ya kuingia darasani ({pref_lang})...")
    active_q = q_input.strip() if q_input else None

    if voice_clip is not None:
        ab = voice_clip.getvalue()
        if st.session_state.get("last_ab") != len(ab):
            st.session_state.last_ab = len(ab)
            try:
                tr = client.audio.transcriptions.create(file=("q.wav", ab), model="whisper-large-v3-turbo", language=whisper_iso, response_format="json")
                if len(tr.text.strip()) >= 2:
                    active_q = tr.text.strip()
                else:
                    st.warning("🔇 Sijasikia vizuri, tafadhali rudia.")
            except Exception:
                st.warning("🔇 Sijasikia vizuri au sauti haikufika.")

    if active_q:
        st.session_state.coach_history.append({"role": "user", "content": active_q})
        sys_p = f"You are an elite Academic Co-Pilot preparing {st.session_state.full_name} ({teacher_role}, {country}, {edu_level}, Subject: {st.session_state.subject_area}) before entering class. Respond in {pref_lang}. Think from first principles with zero errors. If you do not know a specific fact with certainty, state clearly that you do not know and never guess."
        msgs = [{"role": "system", "content": sys_p}] + st.session_state.coach_history[-10:]
        with st.spinner("🧠 AI inakuandaa kabla ya kuingia darasani..."):
            cr = client.chat.completions.create(model="openai/gpt-oss-120b", messages=msgs, temperature=0.2, max_tokens=1600)
            st.session_state.coach_history.append({"role": "assistant", "content": cr.choices[0].message.content})

    for msg in st.session_state.coach_history:
        with st.chat_message(msg["role"], avatar="👨‍🏫" if msg["role"] == "user" else "🧠"):
            st.markdown(msg["content"])
with tab3:
    st.subheader("📚 Lesson Prep, Practicals, Labeled Diagrams & Auto-Next Lesson")
    lc1, lc2, lc3 = st.columns(3)
    with lc1:
        prep_subj = st.text_input("📘 Somo / Course:", value=st.session_state.subject_area)
    with lc2:
        prep_class = st.text_input("🏫 Darasa / Mwaka:", value="Grade 8 / Form 3 / Year 1")
    with lc3:
        prep_dur = st.text_input("⏱️ Muda wa Kipindi:", value="80 Minutes (Double Practical)" if "Lab" in st.session_state.get("last_prep_type", "") else "40 Minutes")

    current_topic = st.text_area("🎯 Mada ya Leo (Current Topic / Practical Experiment):", height=80)
    opt_l1, opt_l2 = st.columns([2, 1])
    with opt_l1:
        prep_type = st.selectbox("📑 Chagua Unachotaka Kuandaa:", [
            "Complete Lesson Plan + Labeled Chalkboard Notes + Student Practice",
            "Practical Lesson / Lab & Workshop Demonstration + Observation Table",
            "Detailed Classroom Teaching Notes with Well-Labeled Diagrams",
            "Termly Scheme of Work (Kulingana na Mtaala wa Nchi)",
            "Student Practice Assessment / Classwork Assignment + Marking Key"
        ])
        st.session_state.last_prep_type = prep_type
    with opt_l2:
        st.write("")
        include_labeled_diag = st.checkbox("🖼️ Weka Michoro Yenye Lebo (Notes / Apparatus)", value=True)

    pb1, pb2 = st.columns(2)
    btn_prep_now = pb1.button("✨ Andaa Somo / Practical ya Leo", use_container_width=True)
    btn_next_lesson = pb2.button("⏭️ AUTO-PREPARE SOMO LINALOFUATA", use_container_width=True)

    if (btn_prep_now or btn_next_lesson) and current_topic.strip():
        is_next = btn_next_lesson
        is_prac = "Practical" in prep_type
        diag_instruction = f"VISUAL DIAGRAM RULE: Reason strictly from the subject ({prep_subj}) and topic ({current_topic}). Synthesize 1 or 2 clean, accurate, well-labeled inline SVG diagrams (width='640' height='280' viewBox='0 0 640 280') on a white background (<rect width='640' height='280' fill='#ffffff' stroke='#000000' stroke-width='2'/>) showing the exact biological/scientific structure or laboratory/workshop apparatus setup with clear pointer lines and text labels. Wrap each SVG strictly between [[SVG_START]] and [[SVG_END]]!" if include_labeled_diag else "DO NOT include any [[SVG_START]] tags."
        prac_instruction = "PRACTICAL LESSON REQUIREMENTS: Structure this as a hands-on Practical Class including: (1) Complete List of Apparatus, Reagents, Tools & Materials Needed, (2) Mandatory Lab/Workshop Safety Precautions, (3) Step-by-Step Experimental/Practical Procedure, (4) Blank Markdown Observation/Data Table for students to record findings, and (5) Expected Practical Results, Analysis Questions & Teacher's Answer Key." if is_prac else "Include official curriculum Lesson Development (Introduction, Body, Conclusion), Chalkboard Teaching Notes, Student Practice Questions, and Teacher's Answer Key."
        task_directive = f"Deduce the NEXT sequential syllabus topic after '{current_topic}' in {country} ({edu_level}) for {prep_subj}, and prepare a complete lesson/practical for that NEXT topic!" if is_next else f"Prepare a complete, curriculum-aligned {prep_type} for the topic: '{current_topic}'."

        prep_prompt = f"""
        You are a Senior Curriculum Specialist & Master Educator for {st.session_state.school_name} ({country} — {edu_level}), assisting {st.session_state.full_name} ({teacher_role}).
        Subject: {prep_subj} | Class: {prep_class} | Duration: {prep_dur} | Language: {pref_lang}.
        {task_directive}

        EXECUTION RULES:
        1. Follow the official curriculum structure of {country} at {edu_level}.
        2. {prac_instruction}
        3. {diag_instruction}
        4. Write fluently in {pref_lang}.
        """
        with st.spinner("📚 AI inaandaa somo, practical setup, na michoro yenye lebo..."):
            pr = client.chat.completions.create(model="openai/gpt-oss-120b", messages=[{"role": "user", "content": prep_prompt}], temperature=0.2, max_tokens=3000)
            st.session_state.lesson_out = pr.choices[0].message.content
            tag_lbl = "⏭️ [NEXT LESSON]" if is_next else ("🔬 [PRACTICAL]" if is_prac else "📚 [LESSON PREP]")
            save_teacher_work(st.session_state.login_id, f"{tag_lbl} {prep_subj} - {current_topic[:35]}", st.session_state.lesson_out)
            log_record_of_work(st.session_state.login_id, str(pd.Timestamp.now().date()), prep_subj, f"{'(Next) ' if is_next else ''}{current_topic}", "Practical Ready" if is_prac else "Prepared & Ready")
            st.success("✅ Limeandaliwa na kuhifadhiwa kwenye Record of Work!")

    if "lesson_out" in st.session_state:
        raw_lesson = st.session_state.lesson_out
        svg_chunks = re.split(r"(\[\[SVG_START\]\].*?\[\[SVG_END\]\])", raw_lesson, flags=re.DOTALL)
        printable_html = ""
        for chunk in svg_chunks:
            if chunk.startswith("[[SVG_START]]") and chunk.endswith("[[SVG_END]]"):
                svg_code = chunk.replace("[[SVG_START]]", "").replace("[[SVG_END]]", "").strip()
                st.markdown(f'<div style="background:#FFFFFF; padding:12px; border-radius:10px; text-align:center; margin:12px 0;">{svg_code}</div>', unsafe_allow_html=True)
                printable_html += f'<div style="text-align:center; margin:14px 0;">{svg_code}</div>'
            else:
                st.markdown(chunk)
                printable_html += chunk.replace("\n", "<br>")

        full_notes_doc = f"<html><head><meta charset='utf-8'></head><body style='font-family: Times New Roman, serif; padding: 25px; color: #000;'><h2>{st.session_state.school_name.upper()} — {prep_subj.upper()}</h2><p><b>Teacher:</b> {st.session_state.full_name} | <b>Class:</b> {prep_class}</p><hr>{printable_html}</body></html>"
        st.download_button("🖨️ Pakua Somo / Practical & Michoro Tayari Ku-Print (.HTML)", data=full_notes_doc.encode("utf-8"), file_name=f"Lesson_{prep_subj.replace(' ','_')}.html", mime="text/html", use_container_width=True)
with tab4:
    st.subheader("🎬 Auto Teaching Videos (Cheza Video Moja Kwa Moja Darasani)")
    st.caption("Andika mada unayofundisha na mfumo utaleta video halisi za elimu zinazocheza moja kwa moja hapa.")
    vid_topic = st.text_input("🔍 Mada ya Kutafutia Video:", value=st.session_state.subject_area)
    if st.button("▶️ Tafuta & Cheza Video za Kufundishia", use_container_width=True):
        if vid_topic.strip():
            with st.spinner("🎬 Inatafuta video halisi za kufundishia..."):
                import yt_dlp, urllib.parse
                yt_domain = "www." + "youtube.com"
                found_urls = []
                try:
                    ydl_opts = {"quiet": True, "extract_flat": True, "noplaylist": True}
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info = ydl.extract_info(f"ytsearch3:{vid_topic} {edu_level} lesson", download=False)
                        for entry in info.get("entries", []):
                            vid_id = entry.get("id", "")
                            if vid_id:
                                v_url = urllib.parse.urlunparse(("https", yt_domain, "/watch", "", urllib.parse.urlencode({"v": vid_id}), ""))
                                found_urls.append((entry.get("title", "Video Lesson"), v_url))
                except Exception:
                    pass
                st.session_state.found_yt_videos = found_urls
                st.session_state.active_vid_topic = vid_topic.strip()

                v_prompt = f"You are an Educational Media Specialist for {country} ({edu_level}), assisting {st.session_state.full_name} ({teacher_role}). Topic: {vid_topic}. Language: {pref_lang}. Give 3 short, practical bullet points on how the teacher should pause and explain key concepts while showing these videos in class. Write in {pref_lang}."
                vr = client.chat.completions.create(model="openai/gpt-oss-120b", messages=[{"role": "user", "content": v_prompt}], temperature=0.2, max_tokens=900)
                st.session_state.vid_guide_out = vr.choices[0].message.content

    if st.session_state.get("found_yt_videos"):
        for v_title, v_link in st.session_state.found_yt_videos:
            st.markdown(f"**🎥 {v_title}**")
            st.video(v_link)
    elif st.session_state.get("active_vid_topic"):
        import urllib.parse
        yt_domain = "www." + "youtube.com"
        q_fb = f"{st.session_state.active_vid_topic} {edu_level} lesson"
        yt_direct = urllib.parse.urlunparse(("https", yt_domain, "/results", "", urllib.parse.urlencode({"search_query": q_fb}), ""))
        st.link_button(f"📺 Fungua Video za '{st.session_state.active_vid_topic}' Moja Kwa Moja Kwenye YouTube", yt_direct, use_container_width=True)

    if "vid_guide_out" in st.session_state:
        st.markdown("---")
        st.markdown(st.session_state.vid_guide_out)
with tab5:
    st.subheader("🚀 Jifunze Ujuzi Mpya (Teacher Professional Upskilling)")
    st.caption("Chagua au andika ujuzi wowote mpya unaotaka kujifunza ili uwe mwalimu bora zaidi.")
    skill_goal = st.text_input("💡 Ujuzi Unaoitaji Kujifunza (mfano: Digital Classroom Tools, CBC Assessment, Academic Research, School Leadership, Python/AI):")
    if st.button("🎓 Anza Mafunzo ya Ujuzi Huu Hatua Kwa Hatua", use_container_width=True) and skill_goal.strip():
        sk_prompt = f"""
        You are an Executive Teacher Trainer & Professional Development Mentor coaching {st.session_state.full_name} ({teacher_role}, {country}, {edu_level}).
        Skill to Master: **{skill_goal}** | Language: **{pref_lang}**.
        Provide a practical, step-by-step mastery guide:
        1. Core concepts explained simply.
        2. Practical classroom/school implementation steps.
        3. A mini hands-on practice task the teacher can try today.
        Write in {pref_lang}.
        """
        with st.spinner("🎓 AI inaandaa mafunzo yako binafsi..."):
            sr = client.chat.completions.create(model="openai/gpt-oss-120b", messages=[{"role": "user", "content": sk_prompt}], temperature=0.25, max_tokens=2000)
            st.session_state.skill_out = sr.choices[0].message.content
            save_teacher_work(st.session_state.login_id, f"🚀 [SKILL] {skill_goal}", st.session_state.skill_out)

    if "skill_out" in st.session_state:
        st.markdown(st.session_state.skill_out)

with tab6:
    st.subheader(f"🗂️ Kazi Zangu & Endelea Ulipoachia ({st.session_state.school_name})")
    recs = get_records_of_work(st.session_state.login_id)
    if recs:
        st.markdown("#### 📊 Syllabus & Record of Work Tracker")
        st.dataframe(pd.DataFrame(recs, columns=["Tarehe", "Somo", "Mada Iliyofundishwa", "Hali"]), use_container_width=True)

    st.markdown("---")
    saved_items = get_teacher_work(st.session_state.login_id)
    if not saved_items:
        st.info("Bado hujahifadhi kazi yoyote.")
    else:
        for wid, wtitle, wbody in saved_items:
            with st.expander(f"📄 {wtitle} (#{wid})"):
                st.markdown(wbody)
                b_res, b_del = st.columns(2)
                with b_res:
                    if st.button("▶️ Endelea Kutoka Ulipoachia (Resume)", key=f"res_w_{wid}", use_container_width=True):
                        if "LESSON" in wtitle or "NEXT LESSON" in wtitle:
                            st.session_state.lesson_out = wbody
                        else:
                            st.session_state.active_duty_doc = wbody
                        st.success("✅ Kazi imepakiwa! Fungua Tab 1 au Tab 3 kuendelea pale ulipoachia.")
                with b_del:
                    if st.button("🗑️ Futa Kazi Hii", key=f"del_w_{wid}", use_container_width=True):
                        delete_teacher_work(wid, st.session_state.login_id)
                        st.rerun()
      
  
