"""
Ekaksh V3 - Document Verification UI
Upload deed, Aadhaar, PAN, 7/12 extract and get verification results.
Verification runs in a subprocess to avoid "Event loop is closed" when using LlamaParse from Streamlit.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# Set page config first
st.set_page_config(
    page_title="Ekaksh - Document Verification",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for cleaner look
st.markdown("""
<style>
    .main-header {
        font-size: 2rem;
        font-weight: 700;
        color: #1e3a5f;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        color: #5a6c7d;
        margin-bottom: 2rem;
    }
    .decision-pass { color: #0d8050; font-weight: 700; }
    .decision-warning { color: #c77700; font-weight: 700; }
    .decision-reject { color: #c7162b; font-weight: 700; }
    .decision-review { color: #5a6c7d; font-weight: 700; }
    .stMetric {
        background: #f8fafc;
        padding: 1rem;
        border-radius: 8px;
        border-left: 4px solid #1e3a5f;
    }
</style>
""", unsafe_allow_html=True)


def get_upload_dir():
    """Return a persistent temp directory for uploaded files in this session."""
    if "upload_dir" not in st.session_state:
        st.session_state.upload_dir = tempfile.mkdtemp(prefix="ekaksh_uploads_")
    return st.session_state.upload_dir


def save_uploaded_file(uploaded_file, base_dir=None, slot_prefix=None):
    """
    Save a single Streamlit UploadedFile to disk; return path.
    Use slot_prefix (e.g. 'aadhaar_card') so files from different slots never overwrite
    when users upload files with the same name (e.g. 'document.pdf') in multiple slots.
    """
    if uploaded_file is None:
        return None
    base_dir = base_dir or get_upload_dir()
    name = os.path.basename(uploaded_file.name) or "document"
    if slot_prefix:
        # Unique name per slot so Sale Deed and Aadhaar both named "doc.pdf" don't overwrite
        name = f"{slot_prefix}_{name}"
    path = os.path.join(base_dir, name)
    with open(path, "wb") as out:
        out.write(uploaded_file.getvalue())
    return path


def save_uploaded_files(uploaded_files):
    """Save Streamlit UploadedFile objects to disk; return list of paths."""
    if not uploaded_files:
        return []
    base_dir = get_upload_dir()
    paths = []
    for f in uploaded_files:
        if f is None:
            continue
        path = os.path.join(base_dir, f.name)
        with open(path, "wb") as out:
            out.write(f.getvalue())
        paths.append(path)
    return paths


def _safe_attr(obj, attr: str, default=None):
    """Safe getattr; use default for None or missing."""
    val = getattr(obj, attr, default)
    return val if val is not None else default


def render_result(result):
    """Render EkakshVerificationResult in the UI (defensive to missing/optional fields)."""
    decision = _safe_attr(result, "decision")
    decision_val = decision.value if hasattr(decision, "value") else str(decision or "MANUAL_REVIEW")
    if decision_val == "PASS":
        st.success("✅ **Decision: PASS** — Documents verified successfully.")
    elif decision_val == "NEEDS_CORRECTION":
        st.warning("⚠️ **Decision: NEEDS CORRECTION** — Minor issues to fix.")
    elif decision_val == "REJECT":
        st.error("❌ **Decision: REJECT** — Critical issues found.")
    else:
        st.info("🔍 **Decision: MANUAL REVIEW** — Please review manually.")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Overall confidence", f"{_safe_attr(result, 'overall_confidence', 0):.0%}")
    with col2:
        st.metric("Name consistency", f"{_safe_attr(result, 'name_consistency_score', 0):.0%}")
    with col3:
        st.metric("Property consistency", f"{_safe_attr(result, 'property_consistency_score', 0):.0%}")

    st.markdown("---")

    # Documents present / missing
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("📋 Documents present")
        docs_present = _safe_attr(result, "documents_present") or []
        if docs_present:
            for doc in docs_present:
                st.markdown(f"- {doc}")
        else:
            st.caption("None detected")

    with col_b:
        st.subheader("📄 Missing documents")
        missing = (
            _safe_attr(result, "documents_missing_critical")
            or _safe_attr(result, "documents_missing_important")
            or _safe_attr(result, "documents_missing_recommended")
            or _safe_attr(result, "missing_documents")
        )
        if missing:
            for doc in missing:
                st.markdown(f"- {doc}")
        else:
            st.caption("None")

    person_profiles = _safe_attr(result, "person_profiles") or []
    if person_profiles:
        st.subheader("👤 Person profiles")
        for profile in person_profiles:
            if isinstance(profile, dict):
                role = profile.get("role", "Unknown")
                name = profile.get("canonical_name", "Unknown")
                score = profile.get("name_consistency_score", 0)
                ids = profile.get("id_documents") or {}
                with st.expander(f"{str(role).upper()}: {name} (name consistency: {score:.0%})"):
                    if ids:
                        for id_type, id_num in ids.items():
                            st.text(f"{id_type}: {id_num}")

    # What's good / missing / wrong
    st.subheader("Summary")
    tab1, tab2, tab3 = st.tabs(["✅ What's good", "📭 What's missing", "❌ What's wrong"])
    with tab1:
        whats_good = _safe_attr(result, "whats_good") or []
        for item in whats_good:
            st.markdown(f"- {item}")
        if not whats_good:
            st.caption("No items")
    with tab2:
        whats_missing = _safe_attr(result, "whats_missing") or []
        for item in whats_missing:
            st.markdown(f"- {item}")
        if not whats_missing:
            st.caption("No items")
    with tab3:
        whats_wrong = _safe_attr(result, "whats_wrong") or []
        for item in whats_wrong:
            st.markdown(f"- {item}")
        if not whats_wrong:
            st.caption("No items")

    st.markdown("---")
    st.subheader("📝 Summary")
    summary = _safe_attr(result, "summary_en") or ""
    st.markdown(summary if summary else "_No summary generated._")

    all_issues = _safe_attr(result, "all_issues") or []
    if all_issues:
        with st.expander("⚠️ View all issues"):
            for issue in all_issues:
                sev = getattr(issue, "severity", None) if not isinstance(issue, dict) else issue.get("severity")
                sev_val = sev.value if hasattr(sev, "value") else str(sev) if sev else "N/A"
                desc = getattr(issue, "description", None) if not isinstance(issue, dict) else issue.get("description", str(issue))
                if desc is None:
                    desc = str(issue)
                st.markdown(f"**[{sev_val}]** {desc}")
                rec = getattr(issue, "recommendation_en", None) if not isinstance(issue, dict) else issue.get("recommendation_en")
                if rec:
                    st.caption(f"→ {rec}")
                st.markdown("")


def main():
    with st.sidebar:
        st.markdown("### How to use")
        st.markdown("1. Upload each document in its **own** slot (Sale Deed, Aadhaar, PAN, 7/12 Extract).")
        st.markdown("2. Click **Submit for verification**.")
        st.markdown("3. Wait for parsing and verification (1–3 min).")
        st.markdown("4. Review the result below.")
        st.markdown("---")
        st.caption("Supported: PDF, JPG, PNG, TIFF, BMP, GIF, WebP")

    st.markdown('<p class="main-header">Ekaksh — Document Verification</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="sub-header">Upload each document in its slot below, then press Submit for verification.</p>',
        unsafe_allow_html=True,
    )

    # Check API keys
    llama_key = os.getenv("LLAMA_CLOUD_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    if not llama_key or not openai_key:
        st.error(
            "**API keys missing.** Set `LLAMA_CLOUD_API_KEY` and `OPENAI_API_KEY` in your `.env` file or environment."
        )
        st.info("Create a `.env` file in the project root with:\n\n`LLAMA_CLOUD_API_KEY=your_key`\n`OPENAI_API_KEY=your_key`")
        return

    # Separate upload options for each document type
    st.subheader("1. Upload documents")
    accepted = ["pdf", "jpg", "jpeg", "png", "tiff", "tif", "bmp", "gif", "webp"]

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Sale Deed**")
        sale_deed = st.file_uploader(
            "Sale Deed (PDF or image)",
            type=accepted,
            key="sale_deed",
            label_visibility="collapsed",
        )
        if sale_deed:
            st.caption(f"✓ {sale_deed.name}")

        st.markdown("**Aadhaar**")
        aadhaar = st.file_uploader(
            "Aadhaar (PDF or image)",
            type=accepted,
            key="aadhaar",
            label_visibility="collapsed",
        )
        if aadhaar:
            st.caption(f"✓ {aadhaar.name}")

    with col2:
        st.markdown("**PAN Card**")
        pan = st.file_uploader(
            "PAN (PDF or image)",
            type=accepted,
            key="pan",
            label_visibility="collapsed",
        )
        if pan:
            st.caption(f"✓ {pan.name}")

        st.markdown("**7/12 Extract**")
        seven_twelve = st.file_uploader(
            "7/12 Extract (PDF or image)",
            type=accepted,
            key="seven_twelve",
            label_visibility="collapsed",
        )
        if seven_twelve:
            st.caption(f"✓ {seven_twelve.name}")

    # Slots in fixed order: Sale Deed, Aadhaar, PAN, 7/12 (so we can pass expected type per file)
    slot_uploads = [
        ("sale_deed", sale_deed),
        ("aadhaar_card", aadhaar),
        ("pan_card", pan),
        ("property_card_7_12", seven_twelve),
    ]
    all_uploads = [f for _, f in slot_uploads if f is not None]

    if not all_uploads:
        st.info("Upload at least one document in any slot above to enable verification.")
        return

    st.caption(f"Total: {len(all_uploads)} document(s) ready — {[f.name for f in all_uploads]}")

    # Only save files to disk when uploads actually changed (avoids rewriting on every rerun)
    upload_signature = tuple((slot, (f.name, f.size)) for slot, f in slot_uploads if f is not None)
    if upload_signature != st.session_state.get("upload_signature"):
        paths = []
        document_slots = {}
        base_dir = get_upload_dir()
        for type_str, upload in slot_uploads:
            if upload is None:
                continue
            path = save_uploaded_file(upload, base_dir, slot_prefix=type_str)
            if path:
                paths.append(path)
                document_slots[path] = type_str
        st.session_state["upload_signature"] = upload_signature
        st.session_state["saved_paths"] = paths
        st.session_state["document_slots"] = document_slots
    paths = st.session_state.get("saved_paths", [])
    document_slots = st.session_state.get("document_slots", {})

    # Fragment: only this block reruns when you click Submit (rest of page does not)
    @st.fragment
    def verification_section():
        paths = st.session_state.get("saved_paths", [])
        document_slots = st.session_state.get("document_slots", {})
        st.subheader("2. Submit for verification")
        run_verification = st.button("Submit for verification", type="primary")
        if run_verification:
            with st.spinner("Parsing and verifying documents… This may take 1–3 minutes."):
                try:
                    if not paths:
                        st.error("No files could be saved. Please try again.")
                    else:
                        project_dir = os.path.dirname(os.path.abspath(__file__))
                        engine_script = os.path.join(project_dir, "ekaksh_engine.py")
                        fd_slots, slots_path = tempfile.mkstemp(suffix=".json", prefix="ekaksh_slots_")
                        fd_out, result_path = tempfile.mkstemp(suffix=".json", prefix="ekaksh_result_")
                        os.close(fd_out)
                        try:
                            with os.fdopen(fd_slots, "w", encoding="utf-8") as f:
                                json.dump(document_slots, f, indent=0)
                        except Exception:
                            os.close(fd_slots)
                            raise

                        cmd = [
                            sys.executable,
                            "-X", "utf8",
                            engine_script,
                            "--paths", *paths,
                            "--slots-json", slots_path,
                            "--output", result_path,
                        ]
                        env = os.environ.copy()
                        env["PYTHONIOENCODING"] = "utf-8"
                        proc = subprocess.run(
                            cmd,
                            cwd=project_dir,
                            env=env,
                            timeout=600,
                            capture_output=True,
                            text=True,
                            encoding="utf-8",
                            errors="replace",
                        )
                        try:
                            os.unlink(slots_path)
                        except Exception:
                            pass

                        result_loaded = False
                        result_file_existed = os.path.exists(result_path)
                        if result_file_existed:
                            try:
                                with open(result_path, "r", encoding="utf-8") as f:
                                    result_data = json.load(f)
                                from models import EkakshVerificationResult
                                result = EkakshVerificationResult.model_validate(result_data)
                                st.session_state["last_result"] = result
                                st.session_state["verification_id"] = result.verification_id
                                st.session_state["verification_just_done"] = True
                                result_loaded = True
                            except Exception as parse_err:
                                st.error("Could not parse verification result.")
                                st.exception(parse_err)
                            finally:
                                try:
                                    os.unlink(result_path)
                                except Exception:
                                    pass

                        if not result_loaded and not result_file_existed:
                            st.error("Verification process failed — no result file was produced.")
                            if proc.returncode != 0:
                                if proc.stderr:
                                    st.code(proc.stderr, language="text")
                                if proc.stdout:
                                    st.code(proc.stdout, language="text")
                except subprocess.TimeoutExpired:
                    st.error("Verification timed out (10 minutes). Try with fewer or smaller documents.")
                except Exception as e:
                    st.exception(e)
                    st.error("Verification failed. See error above. You can run from command line: `python ekaksh_engine.py --paths <file1> <file2> ... --output result.json`")

        if "last_result" in st.session_state:
            result_obj = st.session_state["last_result"]
            if st.session_state.get("verification_just_done"):
                st.balloons()
                st.session_state["verification_just_done"] = False
            st.subheader("3. Result")
            render_result(result_obj)
            st.caption(f"Verification ID: {st.session_state.get('verification_id', '')}")

    verification_section()


if __name__ == "__main__":
    main()
