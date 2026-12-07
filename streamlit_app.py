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
        st.balloons(); st.success(msg)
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
                    st.session_state["token"] = data["token"]; st.rerun()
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
                            "min_age": int(min_age), "max_age": int(max_age)})
                    if err:
                        st.error(err)
                    else:
                        st.session_state["token"] = data["token"]; st.rerun()


# ------------------------------------------------------------------ public tracker (for trusted contacts)
def _render_track(token: str):
    data, err = api("GET", f"/safety/share/{token}", auth=False)
    if err:
        html(ui.status_card("off", "Tracker unavailable", err))
        return
    who, other = data["first_name"], data["meeting_first_name"]
    when = f"{fmt(data['starts_at'])} to {fmt(data['expected_end'])}"
    s = data["status"]
    if s == "alert" or data["overdue"]:
        html(ui.status_card("bad", f"{who} has not checked in",
                            f"{who} is meeting {other} at {data['place']} ({when}).",
                            f"Please try to reach {who} now. If you cannot, or you are worried, call 112."))
    elif s == "active":
        html(ui.status_card("ok", f"{who}'s date is in progress", f"Meeting {other} at {data['place']}.",
                            f"Expected to end by {fmt(data['expected_end'])}. Last check-in: {fmt(data['last_checkin_at'])}."))
    elif s == "planned":
        html(ui.status_card("wait", f"{who}'s date hasn't started yet", f"Meeting {other} at {data['place']}.", when))
    elif s == "safe":
        html(ui.status_card("ok", f"{who} is safe 🟢", f"{who} marked the date with {other} as finished and safe."))
    else:
        html(ui.status_card("off", "Date cancelled", f"{who} cancelled this date."))
    st.caption("This page refreshes by itself. Shows first names only.")


def track_page(token: str):
    html(ui.logo())
    st.write("")
    if hasattr(st, "fragment"):
        st.fragment(run_every="30s")(_render_track)(token)
    else:
        _render_track(token)
        st.button("🔄 Refresh")


# ------------------------------------------------------------------ AI panel
def ai_panel(user_id: int, me: dict, key_prefix: str):
    if not me.get("ai_available"):
        return
    if not me.get("ai_opt_in"):
        st.caption("✨ Turn on AI help (sidebar) for a match summary and conversation starters.")
        return
    store = st.session_state.setdefault("ai_results", {})
    if st.button("✨ AI coach", key=f"{key_prefix}_ai_{user_id}"):
        with st.spinner("Thinking…"):
            data, err = api("GET", f"/ai/coach/{user_id}")
        if err:
            st.error(err)
        else:
            store[user_id] = data
    res = store.get(user_id)
    if res:
        st.info(res["summary"])
        for t in res["talking_points"]:
            st.markdown(f"- {t}")
        if res["icebreakers"]:
            st.markdown("**Conversation starters** (tap the copy icon)")
            for line in res["icebreakers"]:
                st.code(line, language=None)
        st.caption("AI suggestions can be wrong. Be yourself and use your own judgement.")


# ------------------------------------------------------------------ discover / matched
def do_swipe(user_id: int, name: str, action: str):
    data, err = api("POST", f"/swipes/{user_id}", json={"action": action})
    if err:
        st.session_state["flash"] = ("error", err)
    elif data["matched"]:
        st.session_state["flash"] = ("match", f"🎉 It's a match with {name}! Find them under Matched.")
    elif action == "like":
        st.session_state["flash"] = ("info", f"You liked {name}. We'll tell you if they like you back.")


def discover_page(me):
    html(ui.hero("Discover", "People who share what matters to you", mini=True))
    show_flash()
    if me["answered"] < 8:
        st.info(f"Answer at least 8 questions in **My values** first (you've done {me['answered']}).")
        return
    with st.expander("⚙️ Filters"):
        c1, c2 = st.columns(2)
        limit = c1.slider("How many to show", 3, 30, 10)
        min_score = c2.slider("Minimum match %", 0, 100, 50)
        show_flags = st.checkbox("Also show matches with potential deal-breakers")
    data, err = api("GET", "/matches", params={"limit": limit, "min_score": min_score, "include_dealbreakers": show_flags})
    if err:
        st.error(err)
    elif not data:
        st.warning("No one new to show. Try lowering the minimum match %, or check back as more people join.")
    for m in data or []:
        html(ui.profile_card(m["name"], m["age"], m["city"], m["score"], m["user_id"], m["reasons"], m["friction"],
                             m.get("resemblance"), m["dimension_scores"]))
        b1, b2, _ = st.columns([1, 1, 2])
        if m["liked"]:
            b1.button("💚 Liked", key=f"liked_{m['user_id']}", disabled=True)
        elif b1.button("💚 Like", key=f"like_{m['user_id']}", type="primary"):
            do_swipe(m["user_id"], m["name"], "like"); st.rerun()
        if b2.button("✖ Pass", key=f"pass_{m['user_id']}"):
            do_swipe(m["user_id"], m["name"], "pass"); st.rerun()
        ai_panel(m["user_id"], me, "feed")


def matched_page(me):
    html(ui.hero("Your matches", "They liked you back. Say hello!", mini=True))
    data, err = api("GET", "/connections")
    if err:
        st.error(err)
    elif not data:
        st.info("No mutual matches yet. Like a few people on Discover.")
    for c in data or []:
        html(ui.profile_card(c["name"], c["age"], c["city"], c["score"], c["user_id"], c["reasons"], (),
                             None, None, ribbon="💞 It's a match", extra_line=f"matched {c['matched_at'][:10]}"))
        b1, b2, _ = st.columns([1, 1, 1])
        b1.button("🗓️ Date ideas", key=f"ci_{c['user_id']}", on_click=goto, args=(P_IDEAS,), kwargs={"match_id": c["user_id"]})
        b2.button("🛡️ Plan safely", key=f"cs_{c['user_id']}", on_click=goto, args=(P_SAFE,), kwargs={"match_id": c["user_id"]})
        ai_panel(c["user_id"], me, "conn")


# ------------------------------------------------------------------ date ideas
def ideas_page(me):
    ctx = st.session_state.pop("ctx", None) or {}
    html(ui.hero("Date ideas", "Places and events picked for your vibe", mini=True))
    conns, _ = api("GET", "/connections")
    options = {"Just me": None}
    for c in conns or []:
        options[f"With {c['name']}"] = c["user_id"]
    mid = ctx.get("match_id")
    if mid is not None and mid in options.values():
        st.session_state["ideas_who"] = next(k for k, v in options.items() if v == mid)
    elif st.session_state.get("ideas_who") not in options:
        st.session_state["ideas_who"] = "Just me"
    who = st.selectbox("Planning for", list(options), key="ideas_who")
    match_id = options[who]
    params = {"limit": 6}
    if match_id:
        params["match_id"] = match_id
    data, err = api("GET", "/suggestions", params=params)
    if err:
        st.error(err); return
    st.caption(data.get("note", ""))
    if data.get("events"):
        st.subheader("🎉 Happening around now")
        for e in data["events"]:
            html(ui.event_chip(e))
    st.subheader("📍 Places we think you'll love" if not match_id else "📍 Places for the two of you")
    cols = st.columns(2)
    for i, p in enumerate(data.get("places", [])):
        with cols[i % 2]:
            html(ui.place_card(p))
            st.link_button("📍 Open in Maps", p["map_url"])
            if match_id:
                st.button("🛡️ Plan a safe date here", key=f"plan_{i}", on_click=goto,
                          args=(P_SAFE,), kwargs={"match_id": match_id, "place": p["name"]})


# ------------------------------------------------------------------ safe dates
STATUS_STYLE = {"planned": ("wait", "Planned"), "active": ("ok", "In progress"), "alert": ("bad", "Alert sent"),
                "safe": ("ok", "Finished safely"), "cancelled": ("off", "Cancelled")}


def safety_page(me):
    ctx = st.session_state.pop("ctx", None) or {}
    html(ui.hero("Safe dates", "Meet with confidence. Your people can look out for you.", mini=True))
    html(ui.sos_banner())
    info, _ = api("GET", "/safety/info")
    if info and not (info["email_delivery"] or info["sms_delivery"]):
