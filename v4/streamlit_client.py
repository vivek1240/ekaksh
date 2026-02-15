"""Optional Streamlit thin client for Ekaksh V4 API."""

from __future__ import annotations

import base64
import os
import requests
import streamlit as st
from datetime import timedelta


API_BASE = os.getenv("EKAKSH_V4_API_BASE", "http://localhost:8000/api/v1")
ALLOWED_TYPES = ["pdf", "jpg", "jpeg", "png", "tiff", "bmp", "webp"]
BATCH_SUBMIT_TIMEOUT = 600  # 10 min for large payloads
BATCH_STATUS_TIMEOUT = 15

st.set_page_config(page_title="Ekaksh V4", page_icon="📄", layout="wide")
st.title("Ekaksh V4 — Document Verification")
st.caption("Thin client that calls FastAPI backend endpoints.")

if "bulk_num_apps" not in st.session_state:
    st.session_state.bulk_num_apps = 1
if "last_batch_id" not in st.session_state:
    st.session_state.last_batch_id = None
if "last_batch_app_ids" not in st.session_state:
    st.session_state.last_batch_app_ids = []

mode = st.radio(
    "Mode",
    options=["Single application", "Bulk (multiple applications)"],
    horizontal=True,
    label_visibility="collapsed",
)

if mode == "Single application":
    application_id = st.text_input("Application ID", value="APP-001")
    application_type = st.text_input("Application Type", value="property_transfer")
    uploaded = st.file_uploader(
        "Upload one or more documents",
        type=ALLOWED_TYPES,
        accept_multiple_files=True,
    )

    if st.button("Verify", type="primary", key="single_verify"):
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

else:
    st.markdown("Add one or more applications. Each application has its own ID, type, and documents.")
    st.caption("Bulk runs in the background. After submitting, status and results will update below (auto-refresh every 5s).")
    col_add, _ = st.columns([1, 4])
    with col_add:
        if st.button("➕ Add application", key="add_bulk_app"):
            st.session_state.bulk_num_apps += 1
            st.rerun()

    applications_payload = []
    for i in range(st.session_state.bulk_num_apps):
        with st.expander(f"Application {i + 1}", expanded=(i == 0 or st.session_state.bulk_num_apps <= 3)):
            app_id = st.text_input("Application ID", value=f"APP-{i + 1:03d}", key=f"bulk_app_id_{i}")
            app_type = st.text_input("Application Type", value="property_transfer", key=f"bulk_app_type_{i}")
            files = st.file_uploader(
                "Documents for this application",
                type=ALLOWED_TYPES,
                accept_multiple_files=True,
                key=f"bulk_upload_{i}",
            )
            if app_id.strip() and files:
                docs = []
                for idx, f in enumerate(files, start=1):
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
                applications_payload.append(
                    {
                        "application_id": app_id.strip(),
                        "application_type": app_type.strip(),
                        "documents": docs,
                    }
                )

    if st.button("Verify batch", type="primary", key="bulk_verify"):
        if not applications_payload:
            st.warning("Add at least one application and upload documents for each.")
        else:
            payload = {"applications": applications_payload, "priority": "normal"}
            app_ids = [a["application_id"] for a in applications_payload]
            try:
                with st.spinner(
                    f"Uploading and submitting {len(applications_payload)} application(s)… "
                    "Large batches may take 1–2 minutes."
                ):
                    resp = requests.post(
                        f"{API_BASE}/applications/batch",
                        json=payload,
                        timeout=BATCH_SUBMIT_TIMEOUT,
                    )
                resp.raise_for_status()
                result = resp.json()
                batch_id = result.get("batch_id")
                st.session_state.last_batch_id = batch_id
                st.session_state.last_batch_app_ids = app_ids
                total = result.get("total_applications", 0)
                st.success(f"Batch submitted: **{batch_id}** ({total} application(s))")
                st.json(result)
            except requests.exceptions.Timeout:
                st.error("Request timed out. Try fewer or smaller documents, or increase network timeout.")
                st.info(f"API base used: {API_BASE}")
            except Exception as exc:
                st.error(f"Request failed: {exc}")
                st.info(f"API base used: {API_BASE}")

    batch_id = st.session_state.last_batch_id
    if batch_id:

        @st.fragment(run_every=timedelta(seconds=5))
        def _batch_status():
            bid = st.session_state.get("last_batch_id")
            if not bid:
                return
            st.markdown("---")
            st.markdown("#### Batch status (auto-refreshes every 5s)")
            try:
                status_resp = requests.get(
                    f"{API_BASE}/batches/{bid}",
                    timeout=BATCH_STATUS_TIMEOUT,
                )
                status_resp.raise_for_status()
                status = status_resp.json()
            except Exception as e:
                st.caption(f"Could not fetch status: {e}")
                return
            c1, c2, c3 = st.columns(3)
            with c1:
                st.metric("Completed", status.get("completed", 0))
            with c2:
                st.metric("Failed", status.get("failed", 0))
            with c3:
                st.metric("Pending", status.get("pending", 0))
            st.caption(f"Status: **{status.get('status', '—')}**")
            status_str = status.get("status", "")
            if status_str in ("completed", "completed_with_failures"):
                app_ids = st.session_state.get("last_batch_app_ids") or []
                if app_ids:
                    st.markdown("##### Per-application results")
                    for aid in app_ids:
                        try:
                            r = requests.get(
                                f"{API_BASE}/applications/{aid}/result",
                                timeout=BATCH_STATUS_TIMEOUT,
                            )
                            if r.status_code == 200:
                                res = r.json()
                                with st.expander(f"{aid} — {res.get('decision', '—')}"):
                                    st.json(res)
                            else:
                                st.caption(f"{aid}: result not found ({r.status_code})")
                        except Exception as e:
                            st.caption(f"{aid}: {e}")
            if st.button("Refresh now", key="refresh_batch"):
                st.rerun()

        _batch_status()

