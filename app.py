import os
import time

import anthropic
import streamlit as st

import core

st.set_page_config(page_title="AI Integration Builder", layout="wide")
st.title("AI Integration Builder (prototype)")
st.caption("Paste API docs, get read-only integration code, then check, test and approve it before it touches real data.")

ICON = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
ss = st.session_state
ss.setdefault("docs", "")
ss.setdefault("results", {})
ss.setdefault("audit", [])
ss.setdefault("staged_done", {})


def audit(event: str, ver: str = ""):
    ss.audit.append({"time": time.strftime("%H:%M:%S"), "code version": ver, "event": event})


def on_approve(key: str, model: str, ver: str):
    if ss.get(key):
        audit(f"Customer approved the summary from {model}", ver)


# ---------- Sidebar ----------
try:
    default_key = st.secrets["ANTHROPIC_API_KEY"]
except Exception:
    default_key = os.environ.get("ANTHROPIC_API_KEY", "")

with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("Anthropic API key", type="password", value=default_key)
    models = st.multiselect(
        "Models to compare",
        ["claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5"],
        default=["claude-sonnet-5-5", "claude-haiku-5-5"],
    )
    goal = st.text_input("What to fetch", "List of users and their last activity or usage data")
    st.caption("Flow: 1 docs, 2-3 AI reads and writes, 4 review, 5 sandbox, 6 production, 7 data.")

# ---------- Step 1 ----------
st.header("Step 1. Give the API documentation")
mode = st.radio("Source", ["URL", "Paste text or upload a spec"], horizontal=True)
if mode == "URL":
    url = st.text_input("Docs URL", "https://developer.calendly.com/api-docs/4b402d5ab3edd-calendly-developer")
    if st.button("Fetch docs"):
        try:
            ss.docs = core.fetch_docs(url)
            audit(f"Fetched docs from {url}")
        except Exception as e:
            st.error(f"Could not fetch the page: {e}")
else:
    pasted = st.text_area("Paste the documentation text", height=150)
    up = st.file_uploader("Or upload an OpenAPI spec or text file", type=["json", "yaml", "yml", "txt", "md"])
    if up is not None:
        ss.docs = up.read().decode("utf-8", errors="ignore")
    elif pasted:
        ss.docs = pasted

if ss.docs:
    st.caption(f"{len(ss.docs):,} characters of documentation loaded.")
    if len(ss.docs) < 1500:
        st.warning("Very little text was found. Many docs sites load content with JavaScript, so a simple fetch can miss it. Paste the text or upload the OpenAPI spec instead.")
    with st.expander("Preview documentation text"):
        st.text(ss.docs[:3000])

# ---------- Steps 2-3 ----------
st.header("Steps 2-3. AI reads the docs and writes the code")
if st.button("Generate code", type="primary", disabled=not (ss.docs and api_key and models)):
    client = anthropic.Anthropic(api_key=api_key)
    ss.results = {}
    for m in models:
        with st.spinner(f"{m} is working..."):
            try:
                ss.results[m] = core.generate(client, m, ss.docs, goal)
                audit(f"Generated code with {m}", core.code_version(ss.results[m]["code"]))
            except Exception as e:
                st.error(f"{m} failed: {e}")
if not api_key:
    st.info("Add your Anthropic API key in the sidebar to generate code.")

if ss.results:
    # ---------- Step 4 ----------
    st.header("Step 4. Automatic checks, then your review")
    st.subheader("Model comparison")
    st.dataframe(
        [
            {
                "Model": m,
                "Seconds": r["seconds"],
                "Input tokens": r["tokens_in"],
                "Output tokens": r["tokens_out"],
                "Checks failed": sum(1 for _, s, _ in r["checks"] if s == "fail"),
                "Warnings": sum(1 for _, s, _ in r["checks"] if s == "warn"),
            }
            for m, r in ss.results.items()
        ],
        hide_index=True,
        use_container_width=True,
    )
    tabs = st.tabs(list(ss.results.keys()))
    for tab, (m, r) in zip(tabs, ss.results.items()):
        with tab:
            st.markdown("**Plain-language summary**")
            st.info(r["summary"] or "No summary returned.")
            st.markdown("**Endpoints the code uses**")
            st.dataframe(r["endpoints"], hide_index=True, use_container_width=True)
            st.markdown("**Safeguard checks**")
            st.table([{"": ICON[s], "Check": n, "Detail": d} for n, s, d in r["checks"]])
            with st.expander("View generated code"):
                st.code(r["code"], language="python")

    chosen = st.radio("Use the code from", list(ss.results.keys()), horizontal=True)
    sel = ss.results[chosen]
    ver = core.code_version(sel["code"])
    gate_checks = core.gate_passed(sel["checks"])
    st.caption(f"Code version {ver}. Approvals and runs below apply to this exact version.")

    st.subheader("Risk tier and permissions")
    c1, c2 = st.columns(2)
    has_sb = c1.checkbox("The vendor offers a sandbox or test environment", value=True)
    sensitive = c2.checkbox("The data is sensitive (HR, finance, personal)")
    tier, tier_note = core.risk_tier(sel["checks"], has_sb, sensitive)
    st.markdown(f"**Risk tier: {tier}.** {tier_note}")
    paths = ", ".join(e["path"] for e in sel["endpoints"]) or "none listed"
    st.markdown(f"**Permissions requested:** read-only (GET) on {paths}")

    if not gate_checks:
        st.error("This code failed a safety check, so it is locked. Try another model or regenerate.")
    key_ok = f"reviewed_{ver}"
    reviewed = st.checkbox(
        "I read the summary and understand this code only reads data.",
        key=key_ok, disabled=not gate_checks, on_change=on_approve, args=(key_ok, chosen, ver),
    )
    approver_ok = True
    approver = ""
    if tier == "High":
        approver = st.text_input("Admin approver name (required for High risk)", key=f"appr_{ver}")
        approver_ok = bool(approver.strip())

    # ---------- Step 5 ----------
    st.header("Step 5. Test before production")
    options = (["Vendor sandbox"] if has_sb else []) + ["Small test account", "Production dry run (read-only)"]
    test_mode = st.radio("Test environment", options, horizontal=True)
    st.caption("Every test is capped at 10 records. A mock server (from the docs or spec) is part of the production design but not built in this prototype.")
    sb_token = st.text_input("Token for this test environment", type="password", key="sb")
    sb_url = st.text_input("Base URL override (optional)", key="sburl")
    expected_sb = st.number_input("Expected record count from the vendor's admin screen (optional, 0 = unknown)", min_value=0, value=0, key="expsb")
    if st.button("Run test", disabled=not (reviewed and approver_ok and sb_token)):
        code, out, err = core.run_code(sel["code"], sb_token, 10, sb_url)
        recs = core.load_records(out) if code == 0 else None
        ss.sandbox = {"code": code, "out": out, "err": err, "ver": ver, "recs": recs}
        audit(f"{test_mode} run finished with exit code {code}", ver)
    sb = ss.get("sandbox")
    sandbox_ok = False
    if sb and sb["ver"] == ver:
        (st.success if sb["code"] == 0 else st.error)(f"Exit code {sb['code']}")
        if sb["recs"] is not None:
            status, msg = core.reconcile(len(sb["recs"]), expected_sb or None, 10)
            st.markdown(f"{ICON[status]} **Completeness check:** {msg}")
        st.code(sb["out"][:4000] or "(no output)", language="json")
        with st.expander("Logs"):
            st.text(sb["err"][:4000] or "(no logs)")
        sandbox_ok = sb["code"] == 0 and st.checkbox("The test results look correct.", key=f"sbok_{ver}")

    # ---------- Step 6 ----------
    st.header("Step 6. Run in production")
    unlocked = gate_checks and reviewed and approver_ok and sandbox_ok
    if not unlocked:
        st.warning("Locked until checks pass, you approve the code, the test succeeds and, for High risk, an admin is named.")
    staged_ok = tier == "Low" or ss.staged_done.get(ver, False)
    stage_opts = ["Stage 1: first 100 records"] + (["Full run"] if staged_ok else [])
    stage = st.radio("Rollout", stage_opts, horizontal=True)
    if not staged_ok:
        st.caption("Full run unlocks after a successful Stage 1 for Medium and High risk.")
    pr_token = st.text_input("Production API token (read-only)", type="password", key="pr")
    pr_url = st.text_input("Production base URL (optional)", key="prurl")
    expected_pr = st.number_input("Expected record count from the vendor's admin screen (optional, 0 = unknown)", min_value=0, value=0, key="exppr")
    if st.button("Run in production", disabled=not (unlocked and pr_token)):
        cap = 100 if stage.startswith("Stage 1") else 0
        code, out, err = core.run_code(sel["code"], pr_token, cap, pr_url)
        who = f" (approver: {approver})" if approver else ""
        audit(f"Production {'stage 1' if cap else 'full'} run finished with exit code {code}{who}", ver)
        (st.success if code == 0 else st.error)(f"Exit code {code}")
        recs = core.load_records(out) if code == 0 else None
        if code == 0:
            ss.staged_done[ver] = True
        with st.expander("Logs"):
            st.text(err[:4000] or "(no logs)")
        # ---------- Step 7 ----------
        st.header("Step 7. Data ready for CloudEagle")
        if recs is not None:
            status, msg = core.reconcile(len(recs), expected_pr or None, cap)
            st.markdown(f"{ICON[status]} **Completeness check:** {msg}")
            st.metric("Records fetched", len(recs))
            st.dataframe(recs[:200], use_container_width=True)
            st.caption("In the full product this data flows into CloudEagle to find unused licenses. It is not wired in this prototype.")
        else:
            st.code(out[:4000] or "(no output)", language="json")
    st.caption("Prototype note: code runs in a local subprocess with a minimal environment. The production design runs it in an isolated container that can only reach the vendor's domain.")

# ---------- Audit log ----------
if ss.audit:
    st.header("Audit log")
    st.dataframe(ss.audit, hide_index=True, use_container_width=True)
