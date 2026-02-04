"""
Ekaksh - RTS Document Verification System
Premium UI for Right to Service (RTS) government portal.
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="Ekaksh | RTS Document Verification",
    page_icon="⬡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Premium Dark Theme with Saffron Accent
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&display=swap');
    
    :root {
        --saffron: #FF6B35;
        --saffron-dark: #E85A2A;
        --navy: #0A1628;
        --navy-light: #132238;
        --navy-lighter: #1C3148;
        --slate: #64748B;
        --slate-light: #94A3B8;
        --white: #F8FAFC;
        --success: #10B981;
        --danger: #EF4444;
        --warning: #F59E0B;
    }
    
    .stApp {
        background: linear-gradient(180deg, var(--navy) 0%, #0D1D32 100%);
        font-family: 'Outfit', sans-serif;
    }
    
    #MainMenu, footer, header {visibility: hidden;}
    .stDeployButton {display: none;}
    
    .main .block-container {
        padding: 0;
        max-width: 100%;
    }
    
    .top-nav {
        background: rgba(10, 22, 40, 0.95);
        backdrop-filter: blur(20px);
        border-bottom: 1px solid rgba(255, 107, 53, 0.2);
        padding: 1rem 3rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        position: sticky;
        top: 0;
        z-index: 1000;
    }
    
    .logo-section {
        display: flex;
        align-items: center;
        gap: 1rem;
    }
    
    .logo-icon {
        width: 48px;
        height: 48px;
        background: linear-gradient(135deg, var(--saffron) 0%, var(--saffron-dark) 100%);
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.5rem;
        color: white;
        font-weight: 800;
        box-shadow: 0 4px 20px rgba(255, 107, 53, 0.4);
    }
    
    .logo-text {
        display: flex;
        flex-direction: column;
    }
    
    .logo-title {
        color: var(--white);
        font-size: 1.5rem;
        font-weight: 700;
        letter-spacing: -0.5px;
        line-height: 1.2;
    }
    
    .logo-subtitle {
        color: var(--slate-light);
        font-size: 0.75rem;
        font-weight: 400;
        letter-spacing: 2px;
        text-transform: uppercase;
    }
    
    .nav-badge {
        background: linear-gradient(135deg, var(--saffron) 0%, var(--saffron-dark) 100%);
        color: white;
        padding: 0.5rem 1rem;
        border-radius: 50px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 1px;
    }
    
    .hero {
        padding: 4rem 3rem;
        text-align: center;
        background: radial-gradient(ellipse at top, rgba(255, 107, 53, 0.1) 0%, transparent 60%);
    }
    
    .hero h1 {
        color: var(--white);
        font-size: 3rem;
        font-weight: 800;
        margin: 0;
        letter-spacing: -1px;
    }
    
    .hero h1 span {
        background: linear-gradient(135deg, var(--saffron) 0%, #FFB088 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
    }
    
    .hero p {
        color: var(--slate-light);
        font-size: 1.25rem;
        margin-top: 1rem;
        font-weight: 300;
    }
    
    .app-card {
        background: var(--navy-light);
        border: 1px solid rgba(255, 107, 53, 0.2);
        border-radius: 24px;
        padding: 2rem;
        margin: 0 3rem 2rem;
    }
    
    .app-id-container {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 1.5rem 2rem;
        background: linear-gradient(135deg, rgba(255, 107, 53, 0.1) 0%, rgba(255, 107, 53, 0.05) 100%);
        border-radius: 16px;
        border: 1px solid rgba(255, 107, 53, 0.3);
        margin-bottom: 2rem;
    }
    
    .app-id-left {
        display: flex;
        align-items: center;
        gap: 1rem;
    }
    
    .app-id-icon {
        width: 56px;
        height: 56px;
        background: var(--saffron);
        border-radius: 14px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.5rem;
    }
    
    .app-id-info h3 {
        color: var(--slate-light);
        font-size: 0.75rem;
        font-weight: 500;
        text-transform: uppercase;
        letter-spacing: 2px;
        margin: 0 0 0.25rem 0;
    }
    
    .app-id-info p {
        color: var(--white);
        font-size: 1.5rem;
        font-weight: 700;
        font-family: 'JetBrains Mono', monospace;
        margin: 0;
        letter-spacing: 1px;
    }
    
    .app-id-status {
        display: flex;
        align-items: center;
        gap: 0.5rem;
        padding: 0.5rem 1rem;
        background: rgba(16, 185, 129, 0.2);
        border: 1px solid rgba(16, 185, 129, 0.3);
        border-radius: 50px;
        color: var(--success);
        font-size: 0.875rem;
        font-weight: 500;
    }
    
    .upload-zone {
        border: 2px dashed rgba(255, 107, 53, 0.4);
        border-radius: 20px;
        padding: 3rem;
        text-align: center;
        background: linear-gradient(180deg, rgba(255, 107, 53, 0.05) 0%, transparent 100%);
        transition: all 0.3s ease;
        margin-bottom: 2rem;
    }
    
    .upload-zone:hover {
        border-color: var(--saffron);
        background: rgba(255, 107, 53, 0.1);
    }
    
    .upload-icon {
        width: 80px;
        height: 80px;
        margin: 0 auto 1.5rem;
        background: linear-gradient(135deg, var(--saffron) 0%, var(--saffron-dark) 100%);
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 2rem;
        box-shadow: 0 10px 40px rgba(255, 107, 53, 0.3);
    }
    
    .upload-title {
        color: var(--white);
        font-size: 1.5rem;
        font-weight: 600;
        margin: 0 0 0.5rem 0;
    }
    
    .upload-subtitle {
        color: var(--slate-light);
        font-size: 1rem;
        margin: 0 0 2rem 0;
    }
    
    .doc-chips {
        display: flex;
        flex-wrap: wrap;
        gap: 0.75rem;
        justify-content: center;
        margin-top: 1.5rem;
    }
    
    .doc-chip {
        display: flex;
        align-items: center;
        gap: 0.5rem;
        padding: 0.5rem 1rem;
        background: var(--navy-lighter);
        border: 1px solid rgba(100, 116, 139, 0.3);
        border-radius: 50px;
        color: var(--slate-light);
        font-size: 0.875rem;
        font-weight: 500;
    }
    
    .doc-chip.required {
        border-color: rgba(255, 107, 53, 0.5);
        color: var(--saffron);
    }
    
    .file-list {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
        gap: 1rem;
        margin-top: 1.5rem;
    }
    
    .file-item {
        display: flex;
        align-items: center;
        gap: 0.75rem;
        padding: 1rem;
        background: var(--navy-lighter);
        border-radius: 12px;
        border: 1px solid rgba(100, 116, 139, 0.2);
    }
    
    .file-icon {
        width: 40px;
        height: 40px;
        background: linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%);
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1rem;
    }
    
    .file-info {
        flex: 1;
        min-width: 0;
    }
    
    .file-name {
        color: var(--white);
        font-size: 0.875rem;
        font-weight: 500;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    
    .file-size {
        color: var(--slate);
        font-size: 0.75rem;
    }
    
    .results-container {
        margin: 0 3rem 3rem;
    }
    
    .result-banner {
        padding: 3rem;
        border-radius: 24px;
        text-align: center;
        margin-bottom: 2rem;
        position: relative;
        overflow: hidden;
    }
    
    .result-banner::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        background: url("data:image/svg+xml,%3Csvg width='60' height='60' viewBox='0 0 60 60' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='none' fill-rule='evenodd'%3E%3Cg fill='%23ffffff' fill-opacity='0.05'%3E%3Cpath d='M36 34v-4h-2v4h-4v2h4v4h2v-4h4v-2h-4zm0-30V0h-2v4h-4v2h4v4h2V6h4V4h-4zM6 34v-4H4v4H0v2h4v4h2v-4h4v-2H6zM6 4V0H4v4H0v2h4v4h2V6h4V4H6z'/%3E%3C/g%3E%3C/g%3E%3C/svg%3E");
        opacity: 0.5;
    }
    
    .result-banner.pass {
        background: linear-gradient(135deg, #059669 0%, #047857 100%);
    }
    
    .result-banner.reject {
        background: linear-gradient(135deg, #DC2626 0%, #B91C1C 100%);
    }
    
    .result-banner.review {
        background: linear-gradient(135deg, #D97706 0%, #B45309 100%);
    }
    
    .result-banner.correction {
        background: linear-gradient(135deg, #EA580C 0%, #C2410C 100%);
    }
    
    .result-icon {
        width: 80px;
        height: 80px;
        margin: 0 auto 1.5rem;
        background: rgba(255, 255, 255, 0.2);
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 2.5rem;
        position: relative;
        z-index: 1;
    }
    
    .result-title {
        color: white;
        font-size: 2rem;
        font-weight: 800;
        margin: 0 0 0.5rem 0;
        position: relative;
        z-index: 1;
    }
    
    .result-subtitle {
        color: rgba(255, 255, 255, 0.9);
        font-size: 1.125rem;
        font-weight: 400;
        margin: 0;
        position: relative;
        z-index: 1;
    }
    
    .stats-row {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 1.5rem;
        margin-bottom: 2rem;
    }
    
    .stat-card {
        background: var(--navy-light);
        border: 1px solid rgba(100, 116, 139, 0.2);
        border-radius: 20px;
        padding: 2rem;
        text-align: center;
    }
    
    .stat-value {
        font-size: 3rem;
        font-weight: 800;
        background: linear-gradient(135deg, var(--saffron) 0%, #FFB088 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
        line-height: 1;
    }
    
    .stat-label {
        color: var(--slate-light);
        font-size: 0.875rem;
        font-weight: 500;
        text-transform: uppercase;
        letter-spacing: 1px;
        margin-top: 0.5rem;
    }
    
    .detail-grid {
        display: grid;
        grid-template-columns: repeat(2, 1fr);
        gap: 1.5rem;
    }
    
    .detail-card {
        background: var(--navy-light);
        border: 1px solid rgba(100, 116, 139, 0.2);
        border-radius: 20px;
        padding: 1.5rem;
        overflow: hidden;
    }
    
    .detail-card.full-width {
        grid-column: span 2;
    }
    
    .detail-header {
        display: flex;
        align-items: center;
        gap: 0.75rem;
        margin-bottom: 1.5rem;
        padding-bottom: 1rem;
        border-bottom: 1px solid rgba(100, 116, 139, 0.2);
    }
    
    .detail-icon {
        width: 40px;
        height: 40px;
        background: rgba(255, 107, 53, 0.2);
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.25rem;
    }
    
    .detail-title {
        color: var(--white);
        font-size: 1rem;
        font-weight: 600;
        margin: 0;
    }
    
    .check-item {
        display: flex;
        align-items: center;
        padding: 1rem;
        margin-bottom: 0.5rem;
        background: var(--navy-lighter);
        border-radius: 12px;
        gap: 1rem;
    }
    
    .check-icon {
        width: 32px;
        height: 32px;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 0.875rem;
        flex-shrink: 0;
    }
    
    .check-icon.pass {
        background: rgba(16, 185, 129, 0.2);
        color: var(--success);
    }
    
    .check-icon.fail {
        background: rgba(239, 68, 68, 0.2);
        color: var(--danger);
    }
    
    .check-icon.warn {
        background: rgba(245, 158, 11, 0.2);
        color: var(--warning);
    }
    
    .check-content {
        flex: 1;
    }
    
    .check-title {
        color: var(--white);
        font-size: 0.9375rem;
        font-weight: 500;
        margin: 0 0 0.25rem 0;
    }
    
    .check-desc {
        color: var(--slate-light);
        font-size: 0.8125rem;
        margin: 0;
    }
    
    .issue-card {
        background: rgba(239, 68, 68, 0.1);
        border: 1px solid rgba(239, 68, 68, 0.3);
        border-radius: 12px;
        padding: 1.25rem;
        margin-bottom: 1rem;
    }
    
    .issue-header {
        display: flex;
        align-items: center;
        gap: 0.75rem;
        margin-bottom: 0.75rem;
    }
    
    .issue-badge {
        padding: 0.25rem 0.75rem;
        border-radius: 50px;
        font-size: 0.6875rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    
    .issue-badge.critical {
        background: var(--danger);
        color: white;
    }
    
    .issue-badge.high {
        background: var(--warning);
        color: black;
    }
    
    .issue-title {
        color: var(--white);
        font-size: 0.9375rem;
        font-weight: 600;
        margin: 0;
    }
    
    .issue-desc {
        color: var(--slate-light);
        font-size: 0.875rem;
        margin: 0 0 1rem 0;
        line-height: 1.5;
    }
    
    .issue-action {
        display: flex;
        align-items: flex-start;
        gap: 0.5rem;
        padding: 0.75rem 1rem;
        background: rgba(59, 130, 246, 0.1);
        border: 1px solid rgba(59, 130, 246, 0.3);
        border-radius: 8px;
    }
    
    .issue-action-icon {
        color: #3B82F6;
        font-size: 1rem;
        margin-top: 2px;
    }
    
    .issue-action-text {
        color: #93C5FD;
        font-size: 0.8125rem;
        margin: 0;
        line-height: 1.5;
    }
    
    .party-card {
        display: flex;
        align-items: center;
        gap: 1rem;
        padding: 1rem;
        background: var(--navy-lighter);
        border-radius: 12px;
        margin-bottom: 0.75rem;
    }
    
    .party-avatar {
        width: 48px;
        height: 48px;
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.25rem;
        font-weight: 700;
        color: white;
    }
    
    .party-avatar.buyer {
        background: linear-gradient(135deg, #10B981 0%, #059669 100%);
    }
    
    .party-avatar.seller {
        background: linear-gradient(135deg, #6366F1 0%, #4F46E5 100%);
    }
    
    .party-avatar.owner {
        background: linear-gradient(135deg, #F59E0B 0%, #D97706 100%);
    }
    
    .party-info h4 {
        color: var(--slate-light);
        font-size: 0.75rem;
        font-weight: 500;
        text-transform: uppercase;
        letter-spacing: 1px;
        margin: 0 0 0.25rem 0;
    }
    
    .party-info p {
        color: var(--white);
        font-size: 1rem;
        font-weight: 600;
        margin: 0;
    }
    
    .app-footer {
        text-align: center;
        padding: 2rem;
        color: var(--slate);
        font-size: 0.875rem;
    }
    
    .stFileUploader > div {
        background: transparent !important;
        border: none !important;
    }
    
    .stFileUploader label {
        display: none !important;
    }
    
    .uploadedFile {
        background: var(--navy-lighter) !important;
        border-radius: 12px !important;
        border: 1px solid rgba(100, 116, 139, 0.2) !important;
    }
    
    .stButton > button {
        width: 100%;
        padding: 1.25rem !important;
        background: linear-gradient(135deg, var(--saffron) 0%, var(--saffron-dark) 100%) !important;
        border: none !important;
        border-radius: 16px !important;
        color: white !important;
        font-size: 1.125rem !important;
        font-weight: 700 !important;
        font-family: 'Outfit', sans-serif !important;
        box-shadow: 0 8px 30px rgba(255, 107, 53, 0.4) !important;
        transition: all 0.3s ease !important;
    }
    
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 40px rgba(255, 107, 53, 0.5) !important;
    }
    
    .stDownloadButton > button {
        background: var(--navy-lighter) !important;
        border: 1px solid rgba(100, 116, 139, 0.3) !important;
        color: var(--slate-light) !important;
        box-shadow: none !important;
    }
    
    .stSpinner > div {
        border-top-color: var(--saffron) !important;
    }
    
    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.5; }
    }
    
    @keyframes slideUp {
        from { opacity: 0; transform: translateY(20px); }
        to { opacity: 1; transform: translateY(0); }
    }
    
    .animate-in {
        animation: slideUp 0.5s ease forwards;
    }
</style>
""", unsafe_allow_html=True)


def get_upload_dir():
    if "upload_dir" not in st.session_state:
        st.session_state.upload_dir = tempfile.mkdtemp(prefix="ekaksh_uploads_")
    return st.session_state.upload_dir


def save_uploaded_files(uploaded_files):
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


def generate_application_id():
    now = datetime.now()
    return f"RTS-{now.year}-MH-{now.strftime('%m%d%H%M%S')}"


def _safe_attr(obj, attr, default=None):
    val = getattr(obj, attr, default)
    return val if val is not None else default


def render_nav():
    st.markdown("""
    <div class="top-nav">
        <div class="logo-section">
            <div class="logo-icon">ए</div>
            <div class="logo-text">
                <div class="logo-title">Ekaksh</div>
                <div class="logo-subtitle">Right to Service • Maharashtra</div>
            </div>
        </div>
        <div class="nav-badge">🇮🇳 Government Portal</div>
    </div>
    """, unsafe_allow_html=True)


def render_hero():
    st.markdown("""
    <div class="hero">
        <p style="font-size: 1rem; font-weight: 700; letter-spacing: 4px; color: var(--saffron); margin: 0 0 0.5rem 0; text-transform: uppercase;">Right to Service</p>
        <h1><span>RTS</span> Property Document Verification</h1>
        <p>AI-powered verification system for property transfer applications</p>
    </div>
    """, unsafe_allow_html=True)


def render_result_banner(result):
    decision = _safe_attr(result, "decision")
    decision_val = decision.value if hasattr(decision, "value") else str(decision or "MANUAL_REVIEW")
    confidence = _safe_attr(result, "overall_confidence", 0)
    
    icons = {"PASS": "✓", "REJECT": "✕", "NEEDS_CORRECTION": "!", "MANUAL_REVIEW": "?"}
    titles = {
        "PASS": "Verification Successful",
        "REJECT": "Verification Failed", 
        "NEEDS_CORRECTION": "Corrections Required",
        "MANUAL_REVIEW": "Manual Review Required"
    }
    subtitles = {
        "PASS": f"All documents verified • {confidence:.0%} confidence",
        "REJECT": f"Critical issues found • {confidence:.0%} confidence",
        "NEEDS_CORRECTION": f"Minor issues need attention • {confidence:.0%} confidence",
        "MANUAL_REVIEW": f"Human review recommended • {confidence:.0%} confidence"
    }
    css_class = decision_val.lower().replace("_", "-") if decision_val in ["PASS", "REJECT"] else "review"
    if decision_val == "NEEDS_CORRECTION":
        css_class = "correction"
    
    st.markdown(f"""
    <div class="result-banner {css_class} animate-in">
        <div class="result-icon">{icons.get(decision_val, '?')}</div>
        <h2 class="result-title">{titles.get(decision_val, 'Review Required')}</h2>
        <p class="result-subtitle">{subtitles.get(decision_val, '')}</p>
    </div>
    """, unsafe_allow_html=True)


def render_stats(result):
    confidence = _safe_attr(result, "overall_confidence", 0)
    name_conf = _safe_attr(result, "name_consistency_score", 0)
    prop_conf = _safe_attr(result, "property_consistency_score", 0)
    
    st.markdown(f"""
    <div class="stats-row">
        <div class="stat-card">
            <div class="stat-value">{confidence:.0%}</div>
            <div class="stat-label">Overall Confidence</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">{name_conf:.0%}</div>
            <div class="stat-label">Name Match</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">{prop_conf:.0%}</div>
            <div class="stat-label">Property Match</div>
        </div>
    </div>
    """, unsafe_allow_html=True)


def render_document_checks(result):
    docs_present = _safe_attr(result, "documents_present") or []
    missing_critical = _safe_attr(result, "documents_missing_critical") or []
    doc_display = {
        "sale_deed": ("Sale Deed", "विक्री करारनामा"),
        "aadhaar_card": ("Aadhaar Card", "आधार कार्ड"),
        "pan_card": ("PAN Card", "पॅन कार्ड"),
        "property_card_7_12": ("7/12 Extract", "सातबारा उतारा"),
        "mutation_entry": ("Mutation Entry", "फेरफार नोंद"),
        "gift_deed": ("Gift Deed", "भेट करारनामा"),
    }
    required = ["sale_deed", "aadhaar_card", "pan_card", "property_card_7_12"]
    html = '<div class="detail-card"><div class="detail-header"><div class="detail-icon">📋</div><h3 class="detail-title">Document Checklist</h3></div>'
    for doc_key in required:
        name_en, name_mr = doc_display.get(doc_key, (doc_key.replace("_", " ").title(), ""))
        normalized = [d.lower().replace(" ", "_") for d in docs_present]
        if doc_key in normalized:
            html += f'<div class="check-item"><div class="check-icon pass">✓</div><div class="check-content"><p class="check-title">{name_en}</p><p class="check-desc">{name_mr} • Verified</p></div></div>'
        elif doc_key in [d.lower().replace(" ", "_") for d in missing_critical]:
            html += f'<div class="check-item"><div class="check-icon fail">✕</div><div class="check-content"><p class="check-title">{name_en}</p><p class="check-desc">{name_mr} • Missing (Critical)</p></div></div>'
        else:
            html += f'<div class="check-item"><div class="check-icon warn">–</div><div class="check-content"><p class="check-title">{name_en}</p><p class="check-desc">{name_mr} • Not Submitted</p></div></div>'
    html += '</div>'
    return html


def render_parties(result):
    buyer = _safe_attr(result, "buyer_name") or "Not identified"
    seller = _safe_attr(result, "seller_name") or "Not identified"
    owner = _safe_attr(result, "property_owner_name") or "Not identified"
    
    return f'''
    <div class="detail-card">
        <div class="detail-header">
            <div class="detail-icon">👥</div>
            <h3 class="detail-title">Identified Parties</h3>
        </div>
        <div class="party-card">
            <div class="party-avatar buyer">{buyer[0].upper() if buyer != "Not identified" else "?"}</div>
            <div class="party-info">
                <h4>Buyer / खरेदीदार</h4>
                <p>{buyer}</p>
            </div>
        </div>
        <div class="party-card">
            <div class="party-avatar seller">{seller[0].upper() if seller != "Not identified" else "?"}</div>
            <div class="party-info">
                <h4>Seller / विक्रेता</h4>
                <p>{seller}</p>
            </div>
        </div>
        <div class="party-card">
            <div class="party-avatar owner">{owner[0].upper() if owner != "Not identified" else "?"}</div>
            <div class="party-info">
                <h4>Property Owner (7/12)</h4>
                <p>{owner}</p>
            </div>
        </div>
    </div>
    '''


def render_rule_checks(result):
    rule_checks = _safe_attr(result, "rule_checks") or []
    if not rule_checks:
        return ""
    
    html = '<div class="detail-card full-width"><div class="detail-header"><div class="detail-icon">🔍</div><h3 class="detail-title">Verification Checks</h3></div>'
    
    for check in rule_checks:
        if isinstance(check, dict):
            name = check.get("rule_name", "Unknown")
            status = check.get("status", "UNKNOWN")
            findings = check.get("findings", "")
        else:
            name = getattr(check, "rule_name", "Unknown")
            status = getattr(check, "status", "UNKNOWN")
            findings = getattr(check, "findings", "")
        icon_class = "pass" if status == "PASS" else "fail" if status == "FAIL" else "warn"
        icon = "✓" if status == "PASS" else "✕" if status == "FAIL" else "?"
        html += f'<div class="check-item"><div class="check-icon {icon_class}">{icon}</div><div class="check-content"><p class="check-title">{name}</p><p class="check-desc">{findings[:100]}{"..." if len(findings) > 100 else ""}</p></div></div>'
    
    html += '</div>'
    return html


def render_issues(result):
    rule_checks = _safe_attr(result, "rule_checks") or []
    failed_checks = [c for c in rule_checks if (c.get("status") if isinstance(c, dict) else getattr(c, "status", "")) == "FAIL"]
    
    if not failed_checks:
        return ""
    
    html = '<div class="detail-card full-width"><div class="detail-header"><div class="detail-icon">⚠️</div><h3 class="detail-title">Issues & Required Actions</h3></div>'
    
    for check in failed_checks:
        if isinstance(check, dict):
            name = check.get("rule_name", "Unknown")
            severity = check.get("severity", "HIGH")
            findings = check.get("findings", "")
            recommendation = check.get("recommendation", "Please verify manually.")
        else:
            name = getattr(check, "rule_name", "Unknown")
            severity_obj = getattr(check, "severity", None)
            severity = severity_obj.value if hasattr(severity_obj, "value") else str(severity_obj or "HIGH")
            findings = getattr(check, "findings", "")
            recommendation = getattr(check, "recommendation", "Please verify manually.")
        
        badge_class = "critical" if severity in ["CRITICAL", "critical"] else "high"
        
        html += f'''
        <div class="issue-card">
            <div class="issue-header">
                <span class="issue-badge {badge_class}">{severity}</span>
                <h4 class="issue-title">{name}</h4>
            </div>
            <p class="issue-desc">{findings}</p>
            <div class="issue-action">
                <span class="issue-action-icon">💡</span>
                <p class="issue-action-text"><strong>Action Required:</strong> {recommendation}</p>
            </div>
        </div>'''
    
    html += '</div>'
    return html


def generate_report(result, app_id):
    decision = _safe_attr(result, "decision")
    decision_val = decision.value if hasattr(decision, "value") else str(decision or "MANUAL_REVIEW")
    
    report = f"""
╔══════════════════════════════════════════════════════════════════════════════╗
║                     EKAKSH - RTS DOCUMENT VERIFICATION                       ║
║                        Government of Maharashtra                             ║
╚══════════════════════════════════════════════════════════════════════════════╝

Application ID: {app_id}
Verification ID: {_safe_attr(result, 'verification_id', 'N/A')}
Date & Time: {datetime.now().strftime('%d %B %Y, %H:%M:%S IST')}

══════════════════════════════════════════════════════════════════════════════
                              VERIFICATION RESULT
══════════════════════════════════════════════════════════════════════════════

    Decision: {decision_val}
    Confidence: {_safe_attr(result, 'overall_confidence', 0):.0%}

══════════════════════════════════════════════════════════════════════════════
                              PARTY DETAILS
══════════════════════════════════════════════════════════════════════════════

    Buyer:          {_safe_attr(result, 'buyer_name', 'N/A')}
    Seller:         {_safe_attr(result, 'seller_name', 'N/A')}
    Property Owner: {_safe_attr(result, 'property_owner_name', 'N/A')}

══════════════════════════════════════════════════════════════════════════════
                            DOCUMENTS VERIFIED
══════════════════════════════════════════════════════════════════════════════
"""
    
    docs = _safe_attr(result, "documents_present") or []
    for doc in docs:
        report += f"    [✓] {doc}\n"
    
    missing = _safe_attr(result, "documents_missing_critical") or []
    for doc in missing:
        report += f"    [✗] {doc} (MISSING)\n"
    
    report += """
══════════════════════════════════════════════════════════════════════════════
                          VERIFICATION CHECKS
══════════════════════════════════════════════════════════════════════════════
"""
    
    for check in (_safe_attr(result, "rule_checks") or []):
        if isinstance(check, dict):
            n, s, f = check.get("rule_name"), check.get("status"), check.get("findings")
        else:
            n, s, f = getattr(check, "rule_name", ""), getattr(check, "status", ""), getattr(check, "findings", "")
        icon = "✓" if s == "PASS" else "✗"
        report += f"    [{icon}] {n}: {s}\n        {f}\n\n"
    
    report += """
══════════════════════════════════════════════════════════════════════════════
                            OFFICER SECTION
══════════════════════════════════════════════════════════════════════════════

    Notes: _____________________________________________________________
    
           _____________________________________________________________
    
    Verified By: ____________________  Date: ____________  Signature: ___
    
    Approved By: ____________________  Date: ____________  Signature: ___

══════════════════════════════════════════════════════════════════════════════
                    This is a computer-generated report
                    Ekaksh Document Verification System
══════════════════════════════════════════════════════════════════════════════
"""
    return report


def inject_voice_widget():
    """Inject Pax Voice AI widget into the Streamlit app."""
    import streamlit.components.v1 as components
    components.html("""
    <script>
        // Inject Pax Voice AI widget into parent document
        (function() {
            if (window.parent && window.parent.document) {
                var doc = window.parent.document;
                // Check if widget already exists
                if (!doc.getElementById('pax-voice-widget-script')) {
                    var script = doc.createElement('script');
                    script.id = 'pax-voice-widget-script';
                    script.src = 'https://groq-voice-frontend-production.up.railway.app/widget.js';
                    script.setAttribute('data-position', 'bottom-right');
                    script.setAttribute('data-button-color', '#FF6B35');
                    script.setAttribute('data-button-size', '60');
                    script.setAttribute('data-z-index', '10000');
                    doc.body.appendChild(script);
                }
            }
        })();
    </script>
    """, height=0)


def main():
    render_nav()
    
    llama_key = os.getenv("LLAMA_CLOUD_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    if not llama_key or not openai_key:
        st.error("⚠️ System configuration error. Please contact administrator.")
        return

    if "app_id" not in st.session_state:
        st.session_state.app_id = generate_application_id()
    
    # No result yet - show upload interface
    if "last_result" not in st.session_state:
        render_hero()
        
        # Application card
        st.markdown(f"""
        <div class="app-card animate-in">
            <div class="app-id-container">
                <div class="app-id-left">
                    <div class="app-id-icon">📋</div>
                    <div class="app-id-info">
                        <h3>Application ID</h3>
                        <p>{st.session_state.app_id}</p>
                    </div>
                </div>
                <div class="app-id-status">
                    <span>●</span> Ready for Documents
                </div>
            </div>
        """, unsafe_allow_html=True)
        
        # Upload zone info
        st.markdown("""
            <div class="upload-zone">
                <div class="upload-icon">📄</div>
                <h2 class="upload-title">Drop your documents here</h2>
                <p class="upload-subtitle">Upload Sale Deed, Aadhaar, PAN, 7/12 Extract and other property documents</p>
            </div>
        """, unsafe_allow_html=True)
        
        # Actual file uploader
        uploaded_files = st.file_uploader(
            "Upload",
            type=["pdf", "jpg", "jpeg", "png", "tiff", "tif", "bmp", "gif", "webp"],
            accept_multiple_files=True,
            key="documents",
            label_visibility="collapsed"
        )
        
        if uploaded_files:
            # Show uploaded files
            st.markdown('<div class="file-list">', unsafe_allow_html=True)
            for f in uploaded_files:
                size_kb = f.size / 1024
                st.markdown(f"""
                <div class="file-item">
                    <div class="file-icon">📄</div>
                    <div class="file-info">
                        <div class="file-name">{f.name}</div>
                        <div class="file-size">{size_kb:.1f} KB</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)
            
            # Save files
            sig = tuple((f.name, f.size) for f in uploaded_files)
            if sig != st.session_state.get("upload_sig"):
                st.session_state["saved_paths"] = save_uploaded_files(uploaded_files)
                st.session_state["upload_sig"] = sig
        
        # Required documents info
        st.markdown("""
            <div class="doc-chips">
                <div class="doc-chip required">📜 Sale Deed (Required)</div>
                <div class="doc-chip required">🆔 Aadhaar Card (Required)</div>
                <div class="doc-chip required">💳 PAN Card (Required)</div>
                <div class="doc-chip">📋 7/12 Extract (Recommended)</div>
            </div>
        """, unsafe_allow_html=True)
        
        st.markdown("</div>", unsafe_allow_html=True)  # Close app-card
        
        # Verify button
        st.markdown("<br>", unsafe_allow_html=True)
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            if st.button("🔍  Verify Documents", use_container_width=True, disabled=not uploaded_files):
                paths = st.session_state.get("saved_paths", [])
                if paths:
                    with st.spinner("Analyzing documents... This may take 1-3 minutes."):
                        try:
                            project_dir = os.path.dirname(os.path.abspath(__file__))
                            engine_script = os.path.join(project_dir, "ekaksh_engine.py")
                            fd_out, result_path = tempfile.mkstemp(suffix=".json", prefix="ekaksh_result_")
                            os.close(fd_out)
                            cmd = [
                                sys.executable, "-X", "utf8",
                                engine_script,
                                "--paths", *paths,
                                "--output", result_path,
                            ]
                            proc = subprocess.run(
                                cmd,
                                cwd=project_dir,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                                timeout=600,
                                capture_output=True,
                                text=True,
                                encoding="utf-8",
                                errors="replace",
                            )
                            if os.path.exists(result_path) and os.path.getsize(result_path) > 0:
                                with open(result_path, "r", encoding="utf-8") as f:
                                    result_data = json.load(f)
                                from models import EkakshVerificationResult
                                st.session_state["last_result"] = EkakshVerificationResult.model_validate(result_data)
                                os.unlink(result_path)
                                st.rerun()
                            else:
                                st.error("Verification failed. Please try again.")
                                if proc.stderr:
                                    with st.expander("Error Details"):
                                        st.code(proc.stderr[-2000:])
                        except subprocess.TimeoutExpired:
                            st.error("Verification timed out. Please try with fewer documents.")
                        except Exception as e:
                            st.error(f"Error: {str(e)}")
    
    # Show results
    else:
        result = st.session_state["last_result"]
        
        st.markdown('<div class="results-container animate-in">', unsafe_allow_html=True)
        
        # Application ID bar
        st.markdown(f"""
        <div class="app-id-container" style="margin: 1rem 0 2rem;">
            <div class="app-id-left">
                <div class="app-id-icon">📋</div>
                <div class="app-id-info">
                    <h3>Application ID</h3>
                    <p>{st.session_state.app_id}</p>
                </div>
            </div>
            <div class="app-id-status" style="background: rgba(255, 107, 53, 0.2); border-color: rgba(255, 107, 53, 0.3); color: #FF6B35;">
                <span>●</span> Verification Complete
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        # Result banner
        render_result_banner(result)
        
        # Stats
        render_stats(result)
        
        # Detail grid
        st.markdown('<div class="detail-grid">', unsafe_allow_html=True)
        
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(render_document_checks(result), unsafe_allow_html=True)
        with col2:
            st.markdown(render_parties(result), unsafe_allow_html=True)
        
        st.markdown(render_rule_checks(result), unsafe_allow_html=True)
        st.markdown(render_issues(result), unsafe_allow_html=True)
        
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Summary
        summary = _safe_attr(result, "summary_en")
        if summary:
            st.markdown(f"""
            <div class="detail-card full-width" style="margin-top: 1.5rem;">
                <div class="detail-header">
                    <div class="detail-icon">📝</div>
                    <h3 class="detail-title">Summary</h3>
                </div>
                <p style="color: var(--slate-light); line-height: 1.6;">{summary}</p>
            </div>
            """, unsafe_allow_html=True)
        
        # Action buttons
        st.markdown("<br>", unsafe_allow_html=True)
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            report = generate_report(result, st.session_state.app_id)
            st.download_button(
                "📄 Download Report",
                data=report,
                file_name=f"Ekaksh_Report_{st.session_state.app_id}.txt",
                mime="text/plain",
                use_container_width=True
            )
        
        with col2:
            result_json = json.dumps(result.model_dump(), indent=2, ensure_ascii=False)
            st.download_button(
                "💾 Export JSON",
                data=result_json,
                file_name=f"Ekaksh_Data_{st.session_state.app_id}.json",
                mime="application/json",
                use_container_width=True
            )
        
        with col3:
            if st.button("🔄 New Verification", use_container_width=True):
                st.session_state.pop("last_result", None)
                st.session_state.pop("upload_sig", None)
                st.session_state.app_id = generate_application_id()
                st.rerun()
        
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Footer
        st.markdown(f"""
        <div class="app-footer">
            Verification ID: {_safe_attr(result, 'verification_id', 'N/A')} • 
            Processed: {datetime.now().strftime('%d %B %Y, %H:%M IST')}
        </div>
        """, unsafe_allow_html=True)
    
    # Pax Voice AI Widget - floating mic button for voice assistance
    inject_voice_widget()


if __name__ == "__main__":
    main()
