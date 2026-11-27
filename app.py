import streamlit as st
from docxtpl import DocxTemplate, InlineImage
from docx.shared import Inches
import google.generativeai as genai
import fitz  # PyMuPDF for converting PDF pages to images
import datetime
import io
import re
import zipfile
import os

# --- 1. CORE CONFIGURATION ---
DEPARTMENTS = [
    "English & Languages",
    "Social Sciences & Humanities",
    "Sciences",
    "Management",
    "Commerce",
    "IQAC",
    "Research & Innovation",
    "Physical Education",
    "Committee",
    "Cell",
    "Club"
]

ACADEMIC_YEARS = [
    "2024-25", "2025-26", "2026-27", "2027-28", "2028-29", "2029-30"
]

ALLOWED_EXTENSIONS = ['pdf', 'jpg', 'jpeg', 'png']
IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png'}


def extract_images_from_files(doc, uploaded_files, width_inches=4.5, max_items=None):
    """Converts uploaded images and PDF pages into a list of docxtpl InlineImage objects."""
    if not uploaded_files:
        return []
    if not isinstance(uploaded_files, list):
        uploaded_files = [uploaded_files]

    inline_images = []
    for f in uploaded_files:
        if not f or "." not in f.name:
            continue
        ext = f.name.rsplit(".", 1)[-1].lower()
        file_bytes = f.getvalue()

        if ext in IMAGE_EXTENSIONS:
            inline_images.append(InlineImage(doc, io.BytesIO(file_bytes), width=Inches(width_inches)))
        elif ext == "pdf":
            pdf_doc = fitz.open(stream=file_bytes, filetype="pdf")
            for page in pdf_doc:
                pix = page.get_pixmap(dpi=150)
                img_bytes = pix.tobytes("png")
                inline_images.append(InlineImage(doc, io.BytesIO(img_bytes), width=Inches(width_inches)))
                if max_items and len(inline_images) >= max_items:
                    break
            pdf_doc.close()

        if max_items and len(inline_images) >= max_items:
            break

    return inline_images[:max_items] if max_items else inline_images


# --- 2. AI ENGINE ---
def generate_ai_content(section_name, notes, dept_name="", title_text="", style="formal"):
    model_name = 'gemini-2.5-flash-lite'

    if style == "social":
        rules = (
            "Write a detailed narrative event summary post based on the notes. "
            "Include an engaging hook, a comprehensive body breakdown paragraph, and finish "
            "by dynamically generating exactly 6 to 8 highly relevant trending hashtags based on the "
            f"Department: {dept_name} and Event: {title_text}. Do not use intro fluff or conversational tags."
        )
    elif section_name in ["Objectives", "Learning Outcomes"]:
        rules = (
            "Write exactly 2 lines. Do not use asterisks, hyphens, bullet points, or numbering. "
            "Write as plain, direct text blocks. Avoid generic buzzwords like 'to foster', 'to highlight', or 'tailored to'. "
            "Keep the length of the content strictly proportionate to the volume of input facts provided without exaggerating details."
        )
    else:
        rules = (
            "Formal academic summary. STRICT LIMIT: Max 150 words. No intro fluff or placeholder text. "
            "Keep content strictly proportionate to inputs provided without exaggerating or hallucinating additional events."
        )

    prompt = f"Task: Write '{section_name}' for St. Mary's College. Notes: {notes}. Rules: {rules}"

    try:
        api_key_clean = st.secrets["GEMINI_KEY"].strip().replace('"', '').replace("'", "")
        genai.configure(api_key=api_key_clean)
        model = genai.GenerativeModel(model_name)
        response = model.generate_content(prompt)

        cleaned_text = re.sub(r'[^\x00-\x7F]+', ' ', response.text).replace("**", "").replace("*", "").strip()
        return cleaned_text

    except Exception as e:
        if "429" in str(e) or "quota" in str(e).lower():
            st.error("⚠️ The institutional AI processing limit was temporarily reached. Your files are still secure. Please wait 10 seconds and click Generate again.")
            st.stop()
        else:
            st.error(f"AI Generation Interruption: {e}")
            st.stop()


# --- 3. UI LAYOUT MATRIX SETUP ---
st.set_page_config(page_title="St. Mary's Event Report Generator", layout="wide")

st.markdown("""
    <style>
    div.stButton > button:first-child { background-color: #1F4E78; color: white; border-radius: 4px; }
    div.stDownloadButton > button:first-child { background-color: #2E7D32; color: white; border-radius: 4px; }
    </style>
""", unsafe_allow_html=True)

left_pad, center_logo, right_pad = st.columns([1.8, 0.5, 1.8])
with center_logo:
    try:
        current_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(current_dir, "logo.png")
        with open(logo_path, "rb") as image_file:
            st.image(image_file.read(), use_container_width=True)
    except Exception:
        st.markdown("<h3 style='text-align: center; color: #1F4E78;'>🏫 St. Mary's College</h3>", unsafe_allow_html=True)

st.markdown("<h1 style='font-size: 2.5em; text-align: center; margin-bottom: 0px;'>Event Report Generator</h1>", unsafe_allow_html=True)
st.markdown("<hr style='margin:15px 0px;' />", unsafe_allow_html=True)

if 'iqac_file' not in st.session_state:
    st.session_state.iqac_file = None
if 'sm_file' not in st.session_state:
    st.session_state.sm_file = None

# --- 4. MAIN FORM INPUT SECTION ---
with st.form("main_form"):
    st.subheader("1. Profile")
    c1, c2 = st.columns(2)
    with c1:
        event_title = st.text_input("Event Title", placeholder="Enter official name of the event...")
        event_date = st.date_input("Event Date", datetime.date.today())
        form_dept = st.selectbox("Select Department / Cell", ["-- Select Department --"] + DEPARTMENTS)
    with c2:
        organizer = st.text_input("Event In-charge / Faculty Name", placeholder="Enter organizer's name...")
        participants = st.number_input("No. of Participants", min_value=0, step=1)
        academic_year = st.selectbox("Select Academic Year", ["-- Select Academic Year --"] + ACADEMIC_YEARS)

    placeholder_guidelines = (
        "Please mention the following in bullet points:\n"
        "# Where did event take place...\n"
        "# mention activities/ competitions held\n"
        "# Who were all involved in this?\n"
        "# any chief guest/ resource person?\n"
        "# any special attractions etc"
    )
    raw_notes = st.text_area("Paste Event Notes / Narrative Data here", placeholder=placeholder_guidelines, height=180)

    # --- SECTION 2: SUPPORTING DOCUMENTS STATUS ---
    st.subheader("2. Supporting Documents Status")
    doc_options = ["-- Select Status --", "Attached", "NA"]

    d_cols = st.columns(5)
    att_a = d_cols[0].selectbox("Brochure/Circular", doc_options, key="status_brochure")
    att_b = d_cols[1].selectbox("Photos", doc_options, key="status_photos")
    att_c = d_cols[2].selectbox("List of Participants with signatures", doc_options, key="status_list")
    att_d = d_cols[3].selectbox("Certificates Issued (with title and date)", doc_options, key="status_cert")
    att_e = d_cols[4].selectbox("Winners’ details (If Competition)", doc_options, key="status_winners")

    # --- SECTION 3: UPLOADS ---
    st.subheader("3. Uploads")
    up_col1, up_col2 = st.columns(2)
    with up_col1:
        brochure_file = st.file_uploader("Upload Brochure/Circular", type=ALLOWED_EXTENSIONS)
        attendance_files = st.file_uploader("Upload List of Participants with signatures", type=ALLOWED_EXTENSIONS, accept_multiple_files=True)
        winners_file = st.file_uploader("Upload Winners’ details (If Competition)", type=ALLOWED_EXTENSIONS, accept_multiple_files=True)
    with up_col2:
        non_geotag_photos = st.file_uploader("Upload Non-Geotag Photos", type=ALLOWED_EXTENSIONS, accept_multiple_files=True)
        geotag_photos = st.file_uploader("Upload GeoTag Photos", type=ALLOWED_EXTENSIONS, accept_multiple_files=True)
        certificates_file = st.file_uploader("Upload Certificates Issued (with title and date)", type=ALLOWED_EXTENSIONS, accept_multiple_files=True)

    submit = st.form_submit_button("🚀 Generate Event Report, Social Media Report, and ZIP folder", use_container_width=True)

# --- 5. DATA COMPILATION PIPELINE ---
if submit:
    unselected_docs = []
    if att_a == "-- Select Status --": unselected_docs.append("Brochure/Circular")
    if att_b == "-- Select Status --": unselected_docs.append("Photos")
    if att_c == "-- Select Status --": unselected_docs.append("List of Participants with signatures")
    if att_d == "-- Select Status --": unselected_docs.append("Certificates Issued (with title and date)")
    if att_e == "-- Select Status --": unselected_docs.append("Winners’ details (If Competition)")

    if form_dept == "-- Select Department --":
        st.error("Form Validation Error: Please select an explicit Department/Cell.")
    elif academic_year == "-- Select Academic Year --":
        st.error("Form Validation Error: Please select the explicit Academic Year.")
    elif not event_title.strip():
        st.error("Form Validation Error: Event Title cannot be blank.")
    elif not raw_notes.strip():
        st.error("Form Validation Error: Narrative context notes are required!")
    elif unselected_docs:
        st.error(f"Form Validation Error: Please select either 'Attached' or 'NA' for the following items: {', '.join(unselected_docs)}")
    else:
        try:
            with st.spinner("Executing system processes, compiling layout documents..."):
                iqac_rep = generate_ai_content("Narrative", raw_notes, style="formal")
                obj = generate_ai_content("Objectives", raw_notes, style="formal")
                out = generate_ai_content("Learning Outcomes", raw_notes, style="formal")
                sm_rep = generate_ai_content("Social Media", raw_notes, dept_name=form_dept, title_text=event_title.strip(), style="social")

            def create_doc(template_path, is_iqac=True):
                doc = DocxTemplate(template_path)
                dynamic_dept_header = form_dept if form_dept in ["IQAC", "Research & Innovation"] else f"Department of {form_dept}"

                brochure_imgs = extract_images_from_files(doc, brochure_file, width_inches=4.5, max_items=1)
                geotag_photo_list = extract_images_from_files(doc, geotag_photos, width_inches=3.2, max_items=4)
                non_geotag_photo_list = extract_images_from_files(doc, non_geotag_photos, width_inches=3.2, max_items=4)
                all_photo_list = geotag_photo_list + non_geotag_photo_list

                attendance_photo_list = extract_images_from_files(doc, attendance_files, width_inches=4.5)
                certificate_photo_list = extract_images_from_files(doc, certificates_file, width_inches=4.5)
                winners_photo_list = extract_images_from_files(doc, winners_file, width_inches=4.5)

                has_attendance = bool(attendance_photo_list)
                has_certs = bool(certificate_photo_list)
                has_winners = bool(winners_photo_list)

                ctx = {
                    'event_title': str(event_title).strip(),
                    'event_date': event_date.strftime("%d-%m-%Y"),
                    'academic_year': str(academic_year),
                    'organizer': str(organizer).strip(),
                    'dept': str(form_dept),
                    'dept_header': dynamic_dept_header,
                    'participants': str(participants),
                    'report_body': str(iqac_rep if is_iqac else sm_rep),
                    'objectives': str(obj if is_iqac else ""),
                    'outcomes': str(out if is_iqac else ""),
                    'attach_a': str(att_a), 'attach_b': str(att_b), 'attach_c': str(att_c), 'attach_d': str(att_d), 'attach_e': str(att_e),
                    'brochure_img': brochure_imgs[0] if brochure_imgs else "",
                    'attendance_uploaded': has_attendance,
                    'certificates_uploaded': has_certs,
                    'winners_uploaded': has_winners,
                    'geotag_photo_list': geotag_photo_list,
                    'non_geotag_photo_list': non_geotag_photo_list,
                    'all_photo_list': all_photo_list,
                    'attendance_photo_list': attendance_photo_list,
                    'certificate_photo_list': certificate_photo_list,
                    'winners_photo_list': winners_photo_list,
                }

                for i in range(1, 11):
                    ctx[f'attendance_img_{i}'] = ""
                    ctx[f'certificate_img_{i}'] = ""
                    ctx[f'winners_img_{i}'] = ""
                for i in range(1, 7):
                    ctx[f'image_{i}'] = ""

                for idx, att_img in enumerate(attendance_photo_list[:10], start=1):
                    ctx[f'attendance_img_{idx}'] = att_img

                for idx, cert_img in enumerate(certificate_photo_list[:10], start=1):
                    ctx[f'certificate_img_{idx}'] = cert_img

                for idx, win_img in enumerate(winners_photo_list[:10], start=1):
                    ctx[f'winners_img_{idx}'] = win_img

                for idx, img_obj in enumerate(all_photo_list[:6], start=1):
                    ctx[f'image_{idx}'] = img_obj

                doc.render(ctx)
                buf = io.BytesIO()
                doc.save(buf)
                buf.seek(0)
                return buf

            current_dir = os.path.dirname(os.path.abspath(__file__))
            iqac_template_path = os.path.join(current_dir, "Sample_Event_Report_Template.docx")
            sm_template_path = os.path.join(current_dir, "Social_Media_Report_Template.docx")

            st.session_state.iqac_file = create_doc(iqac_template_path, is_iqac=True)
            st.session_state.sm_file = create_doc(sm_template_path, is_iqac=False)

            st.success("✅ Both institutional documents compiled successfully!")

        except Exception as e:
            st.error(f"System Operational Exception: {e}")

# --- 6. FILE ASSET DOWNLOAD MATRIX LAYERS ---
if st.session_state.iqac_file and st.session_state.sm_file:
    dl_col1, dl_col2, dl_col3 = st.columns(3)

    dl_col1.download_button(
        label="⬇️ Download IQAC Word Report Doc",
        data=st.session_state.iqac_file,
        file_name=f"IQAC_Report_{event_title.replace(' ', '_')}.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        use_container_width=True
    )
    dl_col2.download_button(
        label="⬇️ Download Social Media Compilation Doc",
        data=st.session_state.sm_file,
        file_name=f"Social_Media_Brief_{event_title.replace(' ', '_')}.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        use_container_width=True
    )

    if non_geotag_photos:
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for idx, file_asset in enumerate(non_geotag_photos):
                file_bytes = file_asset.read()
                file_ext = file_asset.name.split(".")[-1]
                archive_name = f"Document_{idx+1}.{file_ext}"
                zip_file.writestr(archive_name, file_bytes)
                file_asset.seek(0)

        zip_buffer.seek(0)
        clean_folder_title = event_title.replace(" ", "_")

        dl_col3.download_button(
            label="📦 Download Non-GeoTag Photos Zip Folder",
            data=zip_buffer,
            file_name=f"{clean_folder_title}_NonGeotag.zip",
            mime="application/zip",
            use_container_width=True
        )
    else:
        dl_col3.markdown("<button disabled style='width:100%; height:43px; border-radius:4px; background-color:#eaeaea; border:none; color:#aaa; font-weight:bold;'>No Non-GeoTag Photos to Archive</button>", unsafe_allow_html=True)

st.markdown("<br><hr/><p style='text-align: center; font-size: 1.05em; font-weight: bold; color: #555;'>Developed by IQAC @ St. Mary's</p>", unsafe_allow_html=True)
