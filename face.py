"""
Streamlit frontend. Run (API already running on :8000):   streamlit run streamlit_app.py
Settings: API_URL, APP_NAME, APP_TAGLINE, APP_UTC_OFFSET_MIN (default 330 = India) in .env or the environment.
"""
try:
    import envfile  # noqa: F401
except ImportError:
    pass

import os
from datetime import datetime, timedelta, timezone

import requests
import streamlit as st

import ui
from branding import APP_NAME, APP_TAGLINE

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000").rstrip("/")
LOCAL_TZ = timezone(timedelta(minutes=int(os.environ.get("APP_UTC_OFFSET_MIN", "330"))))

st.set_page_config(page_title=f"{APP_NAME} · {APP_TAGLINE}", page_icon="💞", layout="centered",
                   initial_sidebar_state="expanded")
st.markdown(ui.inject_css(), unsafe_allow_html=True)


def html(s: str):
    st.markdown(s, unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers
def api(method: str, path: str, auth: bool = True, **kwargs):
    """Returns (data, error_message). Never raises on HTTP errors."""
    headers = {}
    if auth and st.session_state.get("token"):
        headers["Authorization"] = f"Bearer {st.session_state['token']}"
    try:
        r = requests.request(method, API_URL + path, headers=headers, timeout=65, **kwargs)
    except requests.RequestException:
        return None, (
            f"Cannot reach the server at {API_URL}. "
            "If the backend was asleep on Render, wait 10 seconds and try again."
        )
    if r.status_code == 401 and auth:
        st.session_state.pop("token", None)
        return None, "Session expired. Please log in again."
    if not r.ok:
        try:
            detail = r.json().get("detail")
            if isinstance(detail, list):
                detail = "; ".join(f"{'.'.join(map(str, d['loc'][1:]))}: {d['msg']}" for d in detail)
        except Exception:
            detail = r.text
        return None, str(detail)
    return r.json(), None


@st.cache_data(ttl=300)
def load_questions():
    r = requests.get(API_URL + "/questions", timeout=65)
    r.raise_for_status()
    return r.json()


def to_local(iso_s: str) -> datetime:
    return datetime.strptime(iso_s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(LOCAL_TZ)


def fmt(iso_s) -> str:
    return to_local(iso_s).strftime("%a %d %b, %I:%M %p") if iso_s else "-"


def goto(page: str, **ctx):
    """Button callback: jump to another page and pass a little context along."""
    st.session_state["nav"] = page
    st.session_state["ctx"] = ctx


def show_flash():
    kind, msg = st.session_state.pop("flash", (None, None))
    if kind == "match":
        st.balloons()
        st.success(msg)
    elif kind == "error":
        st.error(msg)
    elif kind == "info":
        st.info(msg)


P_DISCOVER, P_MATCHED, P_IDEAS, P_SAFE = "💘  Discover", "💞  Matched", "🗓️  Date ideas", "🛡️  Safe dates"
P_VALUES, P_FACE, P_AI, P_CONCIERGE = "📝  My values", "🪞  Face match", "✨  AI help", "💬  AI Concierge"


# ------------------------------------------------------------------ landing + auth
def landing():
    html(ui.hero("Love that fits your values",
                 f"{APP_NAME} matches you on what really matters: family, money, lifestyle and beliefs. "
                 f"Then it helps you plan and enjoy dates safely."))
    c1, c2, c3 = st.columns(3)
    c1.markdown(ui.feature_card("💞", "Values first", "Matches built on shared values, with a clear 'why you matched'."), unsafe_allow_html=True)
    c2.markdown(ui.feature_card("🛡️", "Safe dates", "Share your date with people you trust and get check-in alerts."), unsafe_allow_html=True)
    c3.markdown(ui.feature_card("🗓️", "Date ideas", "Places and events picked for the two of you."), unsafe_allow_html=True)
    st.write("")
    tab_login, tab_signup = st.tabs(["Log in", "Create account"])
    with tab_login:
        with st.form("login"):
            email = st.text_input("Email")
            pw = st.text_input("Password", type="password")
            if st.form_submit_button("Log in", type="primary"):
                with st.spinner("Signing in (may take ~30s if server is waking up)…"):
                    data, err = api("POST", "/login", auth=False, json={"email": email.strip(), "password": pw})
                if err:
                    st.error(err)
                else:
                    st.session_state["token"] = data["token"]
                    st.rerun()
    with tab_signup:
        with st.expander("📜 Terms of Use (18+ Only)"):
            st.markdown(
                f"- **Adults Only (18+):** You must be at least **18 years of age** to create an account or use {APP_NAME}. "
                "Accounts found to belong to minors will be removed immediately.\n"
                "- **Honest Representation:** Provide your real age and truthful values responses.\n"
                "- **Respect & Safety:** Harassment, abuse, or sharing another member's private details is strictly prohibited."
            )
        with st.form("signup"):
            name = st.text_input("Name")
            email = st.text_input("Email", key="su_email")
            pw = st.text_input("Password (8+ characters)", type="password", key="su_pw")
            c1, c2 = st.columns(2)
            age = c1.number_input("Age (18+)", 18, 80, 25)
            city = c2.text_input("City", "Chennai")
            gender = c1.selectbox("I am", ["female", "male", "non-binary"])
            interested = c2.multiselect("Interested in", ["female", "male", "non-binary"])
            a1, a2 = st.columns(2)
            min_age = a1.number_input("Preferred min age", 18, 80, 21)
            max_age = a2.number_input("Preferred max age", 18, 80, 35)
            over_18 = st.checkbox("I confirm that I am 18 years of age or older and agree to the Terms of Use.")
            consent = st.checkbox("I agree to the Privacy Policy and consent to my data being processed for matching.")
            if st.form_submit_button("Create account", type="primary"):
                if int(age) < 18 or not over_18:
                    st.error("You must confirm that you are 18 years of age or older and agree to the Terms of Use.")
                elif not consent:
                    st.error("Privacy consent is required to create an account.")
                elif not interested:
                    st.error("Pick at least one gender you're interested in.")
                else:
                    with st.spinner("Creating your account…"):
                        data, err = api("POST", "/signup", auth=False, json={
                            "email": email.strip(), "password": pw, "name": name.strip(), "age": int(age),
                            "gender": gender, "interested_in": interested, "city": city.strip(),
                            "min_age": int(min_age
