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


def _quick_login(email: str, password: str = "password123"):
    with st.spinner(f"Signing in as {email}…"):
        data, err = api("POST", "/login", auth=False, json={"email": email, "password": password})
    if err:
        st.error(err)
    else:
        st.session_state["token"] = data["token"]
        st.rerun()


P_DISCOVER, P_MATCHED, P_IDEAS, P_SAFE = "💘  Discover", "💞  Matched", "🗓️  Date ideas", "🛡️  Safe dates"
P_VALUES, P_FACE, P_AI, P_CONCIERGE = "📝  My values", "🪞  Face match", "✨  AI help", "💬  AI Concierge"

DIM_PRETTY = {
    "family": "Family plans",
    "finances": "Attitude to money",
    "lifestyle": "Lifestyle",
    "beliefs": "Beliefs & values",
    "ambition": "Ambition & career",
    "communication": "Communication",
}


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

    with st.container(border=True):
        st.caption("🎤 **Live Demo Quick-Login** (1-click switch between seeded Chennai profiles)")
        d1, d2 = st.columns(2)
        if d1.button("👩 Log in as Kayalvizhi (26, Chennai)", key="demo_login_1", use_container_width=True):
            _quick_login("kayalvizhi@example.com")
        if d2.button("👨 Log in as Vetri (28, Chennai)", key="demo_login_2", use_container_width=True):
            _quick_login("vetri@example.com")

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
                            "min_age": int(min_age), "max_age": int(max_age)})
                    if err:
                        st.error(err)
                    else:
                        st.session_state["token"] = data["token"]
                        st.rerun()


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
        min_score = c2.slider("Minimum match %", 0, 100, 0)
        show_flags = st.checkbox("Also show matches with potential deal-breakers", value=True)
    data, err = api("GET", "/matches", params={"limit": limit, "min_score": min_score, "include_dealbreakers": show_flags})
    if err:
        st.error(err)
    elif not data:
        st.warning("No candidates found for your current city/age filters (or you already swiped on everyone).")
        c_seed, c_reset = st.columns(2)
        if c_seed.button("🌱 Load Demo Profiles", type="primary", use_container_width=True):
            _, e = api("POST", "/demo/seed")
            if e:
                st.error(e)
            else:
                st.rerun()
        if c_reset.button("🔄 Reset My Swipes & Reload", use_container_width=True):
            _, e = api("POST", "/demo/seed", params={"reset_my_swipes": True})
            if e:
                st.error(e)
            else:
                st.rerun()
    for m in data or []:
        html(ui.profile_card(m["name"], m["age"], m["city"], m["score"], m["user_id"], m["reasons"], m["friction"],
                             m.get("resemblance"), m["dimension_scores"]))
        dim_scores = m.get("dimension_scores") or {}
        if dim_scores:
            with st.expander("📊 6-Dimension Values Breakdown"):
                cols = st.columns(2)
                for idx, (dim_key, val) in enumerate(dim_scores.items()):
                    label = DIM_PRETTY.get(dim_key, dim_key.title())
                    with cols[idx % 2]:
                        st.caption(f"**{label}**: {val:.0f}%")
                        st.progress(max(0.0, min(1.0, float(val) / 100.0)))
        b1, b2, _ = st.columns([1, 1, 2])
        if m["liked"]:
            b1.button("💚 Liked", key=f"liked_{m['user_id']}", disabled=True)
        elif b1.button("💚 Like", key=f"like_{m['user_id']}", type="primary"):
            do_swipe(m["user_id"], m["name"], "like")
            st.rerun()
        if b2.button("✖ Pass", key=f"pass_{m['user_id']}"):
            do_swipe(m["user_id"], m["name"], "pass")
            st.rerun()
        ai_panel(m["user_id"], me, "feed")


def matched_page(me):
    html(ui.hero("Your matches", "They liked you back. Say hello!", mini=True))
    data, err = api("GET", "/connections")
    if err:
        st.error(err)
    elif not data:
        st.info("No mutual matches yet. Like a few people on Discover.")

    openers_store = st.session_state.setdefault("sent_openers", {})
    ai_store = st.session_state.get("ai_results", {})

    for c in data or []:
        uid = c["user_id"]
        html(ui.profile_card(c["name"], c["age"], c["city"], c["score"], uid, c["reasons"], (),
                             None, None, ribbon="💞 It's a match", extra_line=f"matched {c['matched_at'][:10]}"))
        b1, b2, b3 = st.columns([1, 1, 1])
        b1.button("🗓️ Date ideas", key=f"ci_{uid}", on_click=goto, args=(P_IDEAS,), kwargs={"match_id": uid})
        b2.button("🛡️ Plan safely", key=f"cs_{uid}", on_click=goto, args=(P_SAFE,), kwargs={"match_id": uid})
        if b3.button("💌 Say hello", key=f"sayhi_{uid}"):
            st.session_state[f"chat_open_{uid}"] = not st.session_state.get(f"chat_open_{uid}", False)

        if st.session_state.get(f"chat_open_{uid}"):
            with st.container(border=True):
                st.caption(f"Send a values-based opener to **{c['name']}**")
                cached_ai = ai_store.get(uid)
                if cached_ai and cached_ai.get("icebreakers"):
                    st.caption("Tap an AI icebreaker to fill your message:")
                    for idx, line in enumerate(cached_ai["icebreakers"]):
                        if st.button(f"✨ {line}", key=f"use_ice_{uid}_{idx}"):
                            st.session_state[f"draft_msg_{uid}"] = line
                for sent_txt in openers_store.get(uid, []):
                    st.chat_message("user").write(sent_txt)
                draft = st.text_input(
                    "Your message",
                    key=f"draft_msg_{uid}",
                    placeholder=f"Hi {c['name']}, loved our alignment on {c['reasons'][0].lower() if c['reasons'] else 'values'}!",
                )
                if st.button("Send opener", key=f"send_opener_{uid}", type="primary", disabled=not draft.strip()):
                    openers_store.setdefault(uid, []).append(draft.strip())
                    st.session_state[f"draft_msg_{uid}"] = ""
                    st.rerun()

        ai_panel(uid, me, "conn")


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
        st.error(err)
        return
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
        st.warning("Automatic alerts are **not set up on this server yet**, so contacts won't be messaged "
                   "automatically. Share your tracker link with a friend yourself (for example on WhatsApp).")
    elif info and not info["sms_delivery"]:
        st.caption("Alerts are sent to contacts by email. SMS isn't set up on this server.")
    t_plan, t_dates, t_contacts, t_tips = st.tabs(["🗓️ Plan a date", "📍 My dates", "👪 Trusted contacts", "💡 Safety tips"])

    contacts, _ = api("GET", "/safety/contacts")
    contacts = contacts or []

    with t_plan:
        conns, _ = api("GET", "/connections")
        if not conns:
            st.info("Once you have a mutual match, you can plan a date with them here.")
        else:
            names = {f"{c['name']}": c["user_id"] for c in conns}
            idx = next((i for i, v in enumerate(names.values()) if v == ctx.get("match_id")), 0)
            who = st.selectbox("Who are you meeting?", list(names), index=idx)
            place = st.text_input("Where?", value=ctx.get("place", ""), max_chars=120,
                                  placeholder="A busy public place, e.g. Express Avenue food court")
            now = datetime.now(LOCAL_TZ)
            c1, c2, c3 = st.columns(3)
            d = c1.date_input("Date", value=now.date(), min_value=now.date())
            t = c2.time_input("Start time", value=(now + timedelta(hours=1)).time().replace(second=0, microsecond=0))
            hours = c3.selectbox("Roughly how long?", [1, 1.5, 2, 3, 4, 6], index=2, format_func=lambda h: f"{h} h")
            chosen = st.multiselect("Who should be alerted if you don't check in?", [c["name"] for c in contacts])
            if not contacts:
                st.caption("Add people you trust in the Trusted contacts tab first.")
            if st.button("Create my safe date", type="primary", disabled=not place.strip()):
                start = datetime.combine(d, t, tzinfo=LOCAL_TZ)
                data, err = api("POST", "/safety/dates", json={
                    "match_id": names[who], "place": place.strip(), "starts_at": start.isoformat(),
                    "expected_end": (start + timedelta(hours=hours)).isoformat(),
                    "contact_ids": [c["id"] for c in contacts if c["name"] in chosen]})
                if err:
                    st.error(err)
                else:
                    st.success("Date planned! Open **My dates** and tap Start when you meet.")
                    st.caption("Share this tracker link with someone you trust:")
                    st.code(data["tracker_link"], language=None)

    with t_dates:
        dates, err = api("GET", "/safety/dates")
        if err:
            st.error(err)
        open_dates = [x for x in (dates or []) if x["status"] in ("planned", "active", "alert")]
        past = [x for x in (dates or []) if x["status"] in ("safe", "cancelled")]
        if not open_dates:
            st.info("No open dates. Plan one in the first tab.")
        for x in open_dates:
            kind, label = STATUS_STYLE[x["status"]]
            lines = [f"With {x['match_first_name']} · {fmt(x['starts_at'])} to {fmt(x['expected_end'])}"]
            if x["status"] == "active":
                lines.append(f"Check in or mark yourself safe before {fmt(x['alert_at'])}, or your contacts will be alerted.")
            html(ui.status_card(kind, f"{label}: {x['place']}", *lines))
            i = x["id"]
            if x["status"] == "planned":
                a, b, _ = st.columns([2, 1, 1])
                if a.button("▶ I've met them. Start", key=f"start_{i}", type="primary"):
                    _, e = api("POST", f"/safety/dates/{i}/start")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
                if b.button("Cancel", key=f"cancel_{i}"):
                    _, e = api("POST", f"/safety/dates/{i}/cancel")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
            elif x["status"] == "active":
                a, b, c = st.columns(3)
                if a.button("⏱ Check in (+30 min)", key=f"chk_{i}"):
                    _, e = api("POST", f"/safety/dates/{i}/checkin", json={"extend_minutes": 30})
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
                if b.button("🟢 I'm safe", key=f"safe_{i}", type="primary"):
                    _, e = api("POST", f"/safety/dates/{i}/safe")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
                if st.session_state.get(f"sos_pending_{i}"):
                    st.error("Send an SOS to your trusted contacts now?")
                    y, n = st.columns(2)
                    if y.button("YES, send SOS", key=f"sos_confirm_{i}"):
                        data, e = api("POST", f"/safety/dates/{i}/sos")
                        st.session_state.pop(f"sos_pending_{i}", None)
                        if e:
                            st.error(e)
                        else:
                            sent = [dv["status"] for n_ in data["notified"] for dv in n_["deliveries"]]
                            st.warning("SOS raised. " + ("Messages sent." if "sent" in sent else
                                       "Your contacts were NOT messaged automatically (alerts aren't set up). "
                                       "Call 112 and share your tracker link now."))
                    if n.button("No, cancel", key=f"sos_no_{i}"):
                        st.session_state.pop(f"sos_pending_{i}", None)
                        st.rerun()
                elif c.button("🆘 SOS", key=f"sos_{i}"):
                    st.session_state[f"sos_pending_{i}"] = True
                    st.rerun()
            elif x["status"] == "alert":
                if st.button("🟢 I'm safe now", key=f"safe_{i}", type="primary"):
                    _, e = api("POST", f"/safety/dates/{i}/safe")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
            tlink = x.get("tracker_link", "")
            st.caption("Tracker link for your trusted people:")
            st.code(tlink, language=None)
            if "track=" in tlink:
                tok = tlink.split("track=", 1)[1].split("&", 1)[0]
                st.link_button("👁️ Open Trusted Contact Live View", f"?track={tok}")
        if past:
            with st.expander(f"Past dates ({len(past)})"):
                for x in past:
                    st.write(f"{STATUS_STYLE[x['status']][1]} · {x['place']} · {fmt(x['starts_at'])}")

    with t_contacts:
        st.markdown("People who get alerted if you don't check in. **Only add people who know and agree.**")
        for c in contacts:
            a, b = st.columns([4, 1])
            a.write(f"**{c['name']}** · {c['email'] or ''} {c['phone'] or ''}")
            if b.button("Remove", key=f"delc_{c['id']}"):
                _, e = api("DELETE", f"/safety/contacts/{c['id']}")
                if e:
                    st.error(e)
                else:
                    st.rerun()
        with st.form("add_contact", clear_on_submit=True):
            name = st.text_input("Name")
            c1, c2 = st.columns(2)
            email = c1.text_input("Email")
            phone = c2.text_input("Phone (optional)", placeholder="+91…")
            ok = st.checkbox("This person knows I'm adding them and is happy to be contacted.")
            if st.form_submit_button("Add contact", type="primary"):
                if not ok:
                    st.error("Please confirm they agree to be contacted.")
                else:
                    _, e = api("POST", "/safety/contacts", json={"name": name, "email": email or None, "phone": phone or None})
                    if e:
                        st.error(e)
                    else:
                        st.rerun()

    with t_tips:
        for tip in (info or {}).get("tips", []):
            st.markdown(f"- {tip}")
        st.markdown("**Emergency numbers (India)**")
        for num, what in (info or {}).get("emergency", {}).items():
            st.markdown(f"- **{num}**: {what}")
        st.caption("Numbers can change. Please check them yourself.")


# ------------------------------------------------------------------ my values
def values_page(me):
    html(ui.hero("Your values", "Answer honestly. The better we know you, the better your matches.", mini=True))
    try:
        qdata = load_questions()
    except Exception:
        st.error("Could not load questions from the server.")
        return
    saved, saved_imp = me.get("answers", {}), me.get("importance", {})
    new_answers, new_importance = {}, {}
    dims = qdata["dimensions"]
    tabs = st.tabs([d["label"].title() for d in dims])
    for tab, dim in zip(tabs, dims):
        with tab:
            new_importance[dim["id"]] = st.select_slider(
                f"How important is {dim['label']} to you?", options=[0, 1, 2, 3], value=saved_imp.get(dim["id"], 2),
                format_func=lambda v: ["Not at all", "A little", "Quite", "Essential"][v], key=f"imp_{dim['id']}")
            st.divider()
            for q in [q for q in qdata["questions"] if q["dimension"] == dim["id"]]:
                if q["kind"] == "scale":
                    new_answers[q["id"]] = st.slider(q["text"], 1, 5, int(saved.get(q["id"], 3)), key=q["id"],
                                                     help="1 = strongly disagree / low, 5 = strongly agree / high")
                else:
                    opts = q["options"]
                    idx = opts.index(saved[q["id"]]) if saved.get(q["id"]) in opts else 0
                    new_answers[q["id"]] = st.radio(q["text"], opts, index=idx, key=q["id"], horizontal=True)
    if st.button("💾 Save my answers", type="primary"):
        data, err = api("PUT", "/me/answers", json={"answers": new_answers, "importance": new_importance})
        if err:
            st.error(err)
        else:
            st.success(f"Saved {data['answered']}/{data['total']} answers. Head to Discover!")


# ------------------------------------------------------------------ face + AI settings
def face_page(me):
    html(ui.hero("Face resemblance", "An optional, playful extra", mini=True))
    st.markdown("If you opt in, we can show a small **resemblance badge** on profiles of other people who also opted in, "
                "and use it as a very small tie-breaker. It is a fun extra, **not a prediction of compatibility**.")
    with st.expander("How your photo is handled"):
        st.markdown("- Your photo is analysed in memory and **never saved**. Only an encrypted numeric fingerprint is kept.\n"
                    "- Nobody sees your photo or fingerprint. Others only see a coarse badge, and only if both of you opted in.\n"
                    "- You can delete your face data at any time. That withdraws your consent immediately.")
    status, err = api("GET", "/me/face")
    if err:
        st.error(err)
        return
    if status["enrolled"]:
        st.success(f"Face resemblance is ON (since {status['consent_at'][:10]}).")
        if st.button("Delete my face data and turn off"):
            _, err = api("DELETE", "/me/face")
            if err:
                st.error(err)
            else:
                st.rerun()
        st.divider()
        st.caption("Want to replace your photo? Upload a new one below.")
    consent = st.checkbox("I consent to my face photo being processed to compute a resemblance fingerprint, "
                          "as described above. I can withdraw this at any time.")
    st.caption("Use a clear, front-facing photo of just you, in good light, no sunglasses or heavy filters.")
    photo = st.file_uploader("Your photo", type=["jpg", "jpeg", "png"])
    if st.button("Turn on face resemblance", type="primary", disabled=not (consent and photo)):
        data, err = api("POST", "/me/face", files={"photo": (photo.name, photo.getvalue(), photo.type or "image/jpeg")},
                        data={"consent": "true"})
        if err:
            st.error(err)
        else:
            st.success("Done. Your photo was not stored.")
            st.rerun()


def ai_page(me):
    html(ui.hero("AI help", "A friendly coach for your matches", mini=True))
    if not me.get("ai_available"):
        st.info("The AI helper isn't set up on this server yet.")
        return
    st.markdown("An AI coach can explain **why you matched**, suggest **things to explore together**, and for mutual "
                "matches, offer **conversation starters**.")
    with st.expander("What is shared with the AI provider?"):
        st.markdown("- Only **anonymous** values answers (for example 'prefers saving over spending: 4 out of 5').\n"
                    "- **Never** your name, email, city, age, photos or face data, and nothing you type.\n"
                    "- Suggestions are saved so they load fast. Turning AI help off **deletes** them.\n"
                    "- There is a daily limit on AI requests.")
    if me.get("ai_opt_in"):
        st.success("AI help is ON.")
        if st.button("Turn off and delete saved suggestions"):
            _, err = api("PUT", "/me/ai", json={"enabled": False})
            if err:
                st.error(err)
            else:
                st.rerun()
    else:
        agree = st.checkbox("I agree to anonymous values answers being sent to an AI provider to generate suggestions.")
        if st.button("Turn on AI help", type="primary", disabled=not agree):
            _, err = api("PUT", "/me/ai", json={"enabled": True})
            if err:
                st.error(err)
            else:
                st.rerun()


def concierge_page(me):
    html(ui.hero("AI Concierge", "Fill your values by chatting, plan safe dates, or talk through match friction", mini=True))
    if not me.get("adk_available"):
        st.info("The ADK AI Concierge isn't enabled on this server yet.")
        return
    if not me.get("ai_opt_in"):
        st.warning("Turn on **✨ AI help** in the sidebar first to use the AI Concierge.")
        return

    sid = st.session_state.setdefault("adk_session_id", f"u{me['id']}_chat")
    default_greeting = (
        "Hi! I can help you update your values answers via chat, recommend verified safe public date spots "
        "in your city, or talk through compatibility differences with a match. Try one of the quick prompts below or type your own!"
    )
    history = st.session_state.setdefault("adk_messages", [{"role": "assistant", "content": default_greeting}])

    with st.expander("⚡ Stage Demo Prompts (1-click to run ADK tools)", expanded=True):
        c1, c2 = st.columns(2)
        if c1.button("🧭 Update my values via chat", key="adk_chip_1", use_container_width=True):
            st.session_state["pending_adk_prompt"] = (
                "I prefer quiet weekends at home, I'm a strict vegetarian, and saving money is very important to me. "
                "Can you map these to my values profile and save them?"
            )
            st.rerun()
        if c2.button("📍 Safe vegetarian date in Chennai", key="adk_chip_2", use_container_width=True):
            st.session_state["pending_adk_prompt"] = (
                "Suggest 3 safe, public first-date spots in Chennai for two people who enjoy quiet conversations and vegetarian food."
            )
            st.rerun()
        c3, c4 = st.columns(2)
        if c3.button("⚖️ Coach me on match friction", key="adk_chip_3", use_container_width=True):
            st.session_state["pending_adk_prompt"] = (
                "If I match 85% with someone on family and finances, but we differ on weekend social energy (introvert vs extrovert), "
                "how should we navigate that on a first date?"
            )
            st.rerun()
        if c4.button("🗑️ Reset conversation", key="adk_reset", use_container_width=True):
            st.session_state["adk_session_id"] = f"u{me['id']}_chat_{int(datetime.now().timestamp())}"
            st.session_state["adk_messages"] = [{"role": "assistant", "content": default_greeting}]
            st.rerun()

    for msg in history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    typed = st.chat_input("Ask for date ideas, or say 'Help me set up my values'...")
    prompt = st.session_state.pop("pending_adk_prompt", None) or typed
    if prompt:
        history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Running ADK Concierge…"):
                data, err = api("POST", "/ai/chat", json={"message": prompt, "session_id": sid})
            reply = f"⚠️ {err}" if err else data["reply"]
            st.markdown(reply)
        history.append({"role": "assistant", "content": reply})


# ------------------------------------------------------------------ main
BASE_PAGES = {
    P_DISCOVER: discover_page,
    P_MATCHED: matched_page,
    P_IDEAS: ideas_page,
    P_SAFE: safety_page,
    P_VALUES: values_page,
    P_FACE: face_page,
    P_AI: ai_page,
}


def main():
    track = st.query_params.get("track")
    if isinstance(track, list):
        track = track[0] if track else None
    if track:
        track_page(track)
        return
    if not st.session_state.get("token"):
        landing()
        return
    me, err = api("GET", "/me")
    if err:
        st.error(err)
        if not st.session_state.get("token"):
            st.rerun()
        return

    pages = dict(BASE_PAGES)
    if me.get("adk_available"):
        pages[P_CONCIERGE] = concierge_page

    if st.session_state.get("nav") not in pages:
        st.session_state["nav"] = P_DISCOVER

    with st.sidebar:
        html(ui.logo(light=True))
        st.write("")
        html(ui.H(f'<div class="mn-row">{ui.avatar(me["name"], me["id"], 46)}<div><b>{ui.esc(me["name"])}</b>'
                  f'<div class="mn-tag">{me["answered"]}/{me["total"]} values answered</div></div></div>'))
        st.progress(me["answered"] / me["total"])
        page = st.radio("Menu", list(pages), key="nav", label_visibility="collapsed")
        if st.button("Log out"):
            st.session_state.pop("token", None)
            st.rerun()
    pages[page](me)


main()
