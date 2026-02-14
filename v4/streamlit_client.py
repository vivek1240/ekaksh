"""Optional Streamlit thin client for Ekaksh V4 API."""

from __future__ import annotations

import base64
import os
from pathlib import Path
import requests
import streamlit as st


API_BASE = os.getenv("EKAKSH_V4_API_BASE", "http://localhost:8000/api/v1")

st.set_page_config(page_title="Ekaksh V4", page_icon="📄", layout="wide")
st.title("Ekaksh V4 — Document Verification")
st.caption("Thin client that calls FastAPI backend endpoints.")

application_id = st.text_input("Application ID", value="APP-001")
application_type = st.text_input("Application Type", value="property_transfer")
uploaded = st.file_uploader(
    "Upload one or more documents",
    type=["pdf", "jpg", "jpeg", "png", "tiff", "bmp", "webp"],
    accept_multiple_files=True,
)

if st.button("Verify", type="primary"):
    if not uploaded:
        st.warning("Please upload at least one document.")
    else:
        docs = []
        for idx, f in enumerate(uploaded, start=1):
            raw = f.read()
            docs.append(
                {
                    "document_id": f"doc-{idx}",
                    "filename": f.name,
                    "content_type": f.type or "application/octet-stream",
                    "data": base64.b64encode(raw).decode("ascii"),
                    "expected_type": None,
                }
            )
        payload = {
            "application_id": application_id.strip(),
            "application_type": application_type.strip(),
            "documents": docs,
        }
        try:
            with st.spinner("Verifying..."):
                resp = requests.post(f"{API_BASE}/applications/verify", json=payload, timeout=180)
            resp.raise_for_status()
            result = resp.json()
            st.success(f"Decision: {result.get('decision')}")
            st.json(result)
        except Exception as exc:
            st.error(f"Request failed: {exc}")
            st.info(f"API base used: {API_BASE}")

