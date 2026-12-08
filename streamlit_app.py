"""
Streamlit frontend for Chance — Take a chance on the person, not the profile.
Run: streamlit run streamlit_app.py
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
    """Button callback: jump to another page and pass context along."""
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


P_DISCOVER = "💘  Discover"
P_MATCHED = "💞  Soul Matches"
P_IDEAS = "✨  Smart Date Plans"
P_SAFE = "🛡️  Guardian Safety"
P_VALUES = "📝  My Values"
P_SOUL = "🫧  Soul Mode"
P_AI = "🤖  AI Coach Settings"
P_CONCIERGE = "💬  Chance Concierge"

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
    html(ui.hero(
        "Take a chance on the person, not the profile.",
        f"{APP_NAME} puts values before faces, protects you with Guardian during the date, "
        "and builds Smart Date Plans at verified local venues. Always free for women.",
    ))
    c1, c2, c3 = st.columns(3)
    c1.markdown(
        ui.feature_card("🫧", "No-Face Soul Mode", "Photos stay hidden until both agree. Chat on values and prompts first."),
        unsafe_allow_html=True,
    )
    c2.markdown(
        ui.feature_card("🛡️", "Guardian Safety Team", "4-moment check-ins (Before, Arrival, Mid-Date, Home Safe) + Code Word."),
        unsafe_allow_html=True,
    )
    c3.markdown(
        ui.feature_card("✨", "Smart Date Plans", "Activity plans at verified Chennai partner venues matched to both of you."),
        unsafe_allow_html=True,
    )
    st.write("")

    with st.container(border=True):
        st.caption("🎤 **Live Demo Quick-Login** (1-click switch between Aarthi & Vetri in Chennai)")
        d1, d2 = st.columns(2)
        if d1.button("👩 Log in as Aarthi (26, Chennai)", key="demo_login_1", use_container_width=True):
            _quick_login("aarthi@example.com")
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
        with st.expander("📜 Chance Terms of Use & Women-First Safety Promise (18+ Only)"):
            st.markdown(
                "- **Adults Only (18+):** You must be at least **18 years of age** to create an account or use Chance.\n"
                "- **Soul Mode First:** Photos remain hidden until both matched users explicitly opt in to Reveal.\n"
                "- **Public Venues & Zero Harassment:** Explicitly unwanted messages or offline pressure result in immediate removal.\n"
                "- **Free Core for Women:** Safety features and Soul Mode matching are always free."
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
            over_18 = st.checkbox("I confirm that I am 18 years of age or older and agree to the Chance Terms of Use.")
            consent = st.checkbox("I agree to the Privacy Policy and consent to my values being processed for matching.")
            if st.form_submit_button("Create account", type="primary"):
                if int(age) < 18 or not over_18:
                    st.error("You must confirm that you are 18 years of age or older and agree to the Terms of Use.")
                elif not consent:
                    st.error("Privacy consent is required to create an account.")
                elif not interested:
                    st.error("Pick at least one gender you're interested in.")
                else:
                    with st.spinner("Creating your Chance profile…"):
                        data, err = api("POST", "/signup", auth=False, json={
                            "email": email.strip(), "password": pw, "name": name.strip(), "age": int(age),
                            "gender": gender, "interested_in": interested, "city": city.strip(),
                            "min_age": int(min_age), "max_age": int(max_age)})
                    if err:
                        st.error(err)
                    else:
                        st.session_state["token"] = data["token"]
                        st.rerun()


# ------------------------------------------------------------------ public Guardian tracker
def _render_track(token: str):
    data, err = api("GET", f"/safety/share/{token}", auth=False)
    if err:
        html(ui.status_card("off", "Guardian Tracker unavailable", err))
        return
    who, other = data["first_name"], data["meeting_first_name"]
    when = f"{fmt(data['starts_at'])} to {fmt(data['expected_end'])}"
    s = data["status"]
    if s == "alert" or data["overdue"]:
        html(ui.status_card(
            "bad",
            f"🚨 GUARDIAN ESCALATION: {who} has not checked in",
            f"{who} is meeting {other} at {data['place']} ({when}).",
            f"Guardian protocol: 1) Call {who} directly, 2) Alert trusted contact, 3) Escalate to 112 if unreachable.",
        ))
    elif s == "active":
        html(ui.status_card(
            "ok",
            f"🛡️ Guardian Active: {who}'s date is in progress",
            f"Verified public venue: {data['place']} (meeting {other}).",
            f"Expected end: {fmt(data['expected_end'])} · Last check-in: {fmt(data['last_checkin_at'])}.",
        ))
    elif s == "planned":
        html(ui.status_card(
            "wait",
            f"🛡️ Guardian Scheduled: {who}'s upcoming date",
            f"Venue shared: {data['place']} (meeting {other}).",
            when,
        ))
    elif s == "safe":
        html(ui.status_card(
            "ok",
            f"🟢 Home Safe Confirmed: {who} is safe",
            f"{who} completed Step 4 (Home Safe) after meeting {other} at {data['place']}.",
        ))
    else:
        html(ui.status_card("off", "Date cancelled", f"{who} cancelled this date."))
    st.caption("Chance Guardian Live Feed · Auto-refreshes every 30s · First names only.")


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
        st.caption("🤖 Turn on AI Coach Settings (sidebar) for an anonymous compatibility breakdown & icebreakers.")
        return
    store = st.session_state.setdefault("ai_results", {})
    if st.button("✨ Chance AI Coach", key=f"{key_prefix}_ai_{user_id}"):
        with st.spinner("Analyzing values compatibility…"):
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
            st.markdown("**Values-based conversation starters**")
            for line in res["icebreakers"]:
                st.code(line, language=None)
        st.caption("Privacy-first: AI only saw anonymous numeric scores, never your name or photos.")


# ------------------------------------------------------------------ discover / soul matches
def do_swipe(user_id: int, name: str, action: str):
    data, err = api("POST", f"/swipes/{user_id}", json={"action": action})
    if err:
        st.session_state["flash"] = ("error", err)
    elif data["matched"]:
        st.session_state["flash"] = (
            "match",
            f"🎉 Mutual Values Match with {name}! Open Soul Matches to chat first and unlock Reveal.",
        )
    elif action == "like":
        st.session_state["flash"] = ("info", f"You liked {name}'s values profile. We'll notify you if they match back.")


def discover_page(me):
    html(ui.hero("Discover on Values", "Soul Mode is ON — photos stay hidden until both of you opt in", mini=True))
    show_flash()
    soul_on = st.session_state.setdefault("soul_mode_on", True)
    if soul_on:
        st.success("🫧 **Soul Mode is ON:** Photos are hidden. Match on values, prompts, and shared life goals first.")
    if me["answered"] < 8:
        st.info(f"Answer at least 8 questions in **My Values** first (you've done {me['answered']}).")
        return
    with st.expander("⚙️ Discovery Filters"):
        c1, c2 = st.columns(2)
        limit = c1.slider("How many profiles to show", 3, 30, 10)
        min_score = c2.slider("Minimum values match %", 0, 100, 0)
        show_flags = st.checkbox("Also show profiles with potential deal-breakers", value=True)
    data, err = api("GET", "/matches", params={"limit": limit, "min_score": min_score, "include_dealbreakers": show_flags})
    if err:
        st.error(err)
    elif not data:
        st.warning("No candidates found for your current city/age filters (or you already reviewed everyone).")
        c_seed, c_reset = st.columns(2)
        if c_seed.button("🌱 Load Chennai Demo Profiles", type="primary", use_container_width=True):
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
                             m.get("resemblance"), m["dimension_scores"],
                             ribbon="🫧 Soul Mode · Photo Hidden" if soul_on else None))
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
        elif b1.button("💚 Match on Values", key=f"like_{m['user_id']}", type="primary"):
            do_swipe(m["user_id"], m["name"], "like")
            st.rerun()
        if b2.button("✖ Pass", key=f"pass_{m['user_id']}"):
            do_swipe(m["user_id"], m["name"], "pass")
            st.rerun()
        ai_panel(m["user_id"], me, "feed")


def matched_page(me):
    html(ui.hero("Soul Matches", "Step 2: Soul Chat → Step 3: Reveal Photos (both opt in)", mini=True))
    data, err = api("GET", "/connections")
    if err:
        st.error(err)
    elif not data:
        st.info("No mutual matches yet. Like a few profiles on Discover first.")

    openers_store = st.session_state.setdefault("sent_openers", {})
    ai_store = st.session_state.get("ai_results", {})

    for c in data or []:
        uid = c["user_id"]
        revealed = c.get("mutual_revealed", False)
        ribbon_txt = "🔓 Photos Revealed (Both Opted In)" if revealed else "🫧 Soul Mode · Photos Hidden"
        html(ui.profile_card(c["name"], c["age"], c["city"], c["score"], uid, c["reasons"], (),
                             None, None, ribbon=ribbon_txt, extra_line=f"matched {c['matched_at'][:10]}"))

        # Two-yes photo reveal banner (Slide 9 & Slide 12)
        with st.container(border=True):
            r1, r2 = st.columns([3, 2])
            if revealed:
                r1.success(f"🔓 **Mutual Reveal Complete!** Both you and {c['name']} opted in to unlock photos.")
            elif c.get("i_opted_in_reveal"):
                r1.info(f"⏳ You tapped **Reveal photos**. Waiting for **{c['name']}** to opt in too.")
            elif c.get("they_opted_in_reveal"):
                r1.warning(f"✨ **{c['name']}** wants to reveal photos! Tap **Reveal photos** to unlock.")
            else:
                r1.caption("🫧 **No-Face Mode:** Chat on values first. Photos unlock only when **both** tap Reveal.")

            if not c.get("i_opted_in_reveal"):
                if r2.button("🔓 Reveal photos? (opt in)", key=f"rev_{uid}", type="primary", use_container_width=True):
                    _, e = api("POST", f"/connections/{uid}/reveal")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()

        b1, b2, b3 = st.columns([1, 1, 1])
        b1.button("✨ Smart Date Plans", key=f"ci_{uid}", on_click=goto, args=(P_IDEAS,), kwargs={"match_id": uid})
        b2.button("🛡️ Turn on Guardian", key=f"cs_{uid}", on_click=goto, args=(P_SAFE,), kwargs={"match_id": uid})
        if b3.button("💬 Soul Chat", key=f"sayhi_{uid}"):
            st.session_state[f"chat_open_{uid}"] = not st.session_state.get(f"chat_open_{uid}", False)

        if st.session_state.get(f"chat_open_{uid}"):
            with st.container(border=True):
                st.caption(f"Soul Chat with **{c['name']}** (values-first conversation)")
                cached_ai = ai_store.get(uid)
                if cached_ai and cached_ai.get("icebreakers"):
                    st.caption("Tap a Chance AI prompt starter:")
                    for idx, line in enumerate(cached_ai["icebreakers"]):
                        if st.button(f"✨ {line}", key=f"use_ice_{uid}_{idx}"):
                            st.session_state[f"draft_msg_{uid}"] = line
                for sent_txt in openers_store.get(uid, []):
                    st.chat_message("user").write(sent_txt)
                draft = st.text_input(
                    "Message",
                    key=f"draft_msg_{uid}",
                    placeholder="What does a perfect Sunday look like? Filter coffee and a long walk…",
                )
                if st.button("Send message", key=f"send_opener_{uid}", type="primary", disabled=not draft.strip()):
                    openers_store.setdefault(uid, []).append(draft.strip())
                    st.session_state[f"draft_msg_{uid}"] = ""
                    st.rerun()

        ai_panel(uid, me, "conn")


# ------------------------------------------------------------------ smart date plans (Slide 11)
def ideas_page(me):
    ctx = st.session_state.pop("ctx", None) or {}
    html(ui.hero("Smart Date Plans", "Verified Chennai partner venues tailored to what you both enjoy", mini=True))
    conns, _ = api("GET", "/connections")
    options = {"Just me": None}
    for c in conns or []:
        options[f"With {c['name']}"] = c["user_id"]
    mid = ctx.get("match_id")
    if mid is not None and mid in options.values():
        st.session_state["ideas_who"] = next(k for k, v in options.items() if v == mid)
    elif st.session_state.get("ideas_who") not in options:
        st.session_state["ideas_who"] = "Just me"
    who = st.selectbox("Planning a date for", list(options), key="ideas_who")
    match_id = options[who]
    params = {"limit": 6}
    if match_id:
        params["match_id"] = match_id
    data, err = api("GET", "/suggestions", params=params)
    if err:
        st.error(err)
        return
    st.info(f"💞 **{data.get('note', '')}**")

    st.subheader("📍 Partner Venue Date Plans (Public & Budget-Matched)")
    cols = st.columns(2)
    for i, p in enumerate(data.get("places", [])):
        with cols[i % 2]:
            with st.container(border=True):
                badge = "✅ Chance Partner Venue" if p.get("partner_venue") else "Public Venue"
                price = p.get("price_label", "")
                st.caption(f"{badge} · **{price}**" if price else badge)
                st.markdown(f"#### {p['name']}")
                if p.get("vibe"):
                    st.caption(f"Vibe: {p['vibe']}")
                if p.get("description"):
                    st.write(p["description"])
                st.link_button("📍 Open in Maps", p["map_url"], use_container_width=True)
                if match_id:
                    st.button(
                        "🛡️ Reserve with Guardian on",
                        key=f"plan_{i}",
                        type="primary",
                        use_container_width=True,
                        on_click=goto,
                        args=(P_SAFE,),
                        kwargs={"match_id": match_id, "place": p["name"]},
                    )
                else:
                    st.caption("Match with someone in Discover to reserve with Guardian on.")

    if data.get("events"):
        st.subheader("🎉 Chance Community & Partner Events")
        for e in data["events"]:
            html(ui.event_chip(e))


# ------------------------------------------------------------------ Guardian 4-moment safety + Step 6 feedback
STATUS_STYLE = {
    "planned": ("wait", "1. Before Date · Venue Shared"),
    "active": ("ok", "3. Mid-Date · Guardian Active"),
    "alert": ("bad", "🚨 Escalation · Guardian Alerted"),
    "safe": ("ok", "4. After Date · Home Safe Confirmed"),
    "cancelled": ("off", "Cancelled"),
}


def safety_page(me):
    ctx = st.session_state.pop("ctx", None) or {}
    html(ui.hero("Guardian Safety Team", "4-Moment Check-In: Before · Arrival · Mid-Date · Home Safe", mini=True))
    html(ui.sos_banner())
    info, _ = api("GET", "/safety/info")
    if info and not (info["email_delivery"] or info["sms_delivery"]):
        st.caption("🛡️ **Guardian Live Demo Mode:** Share your live Guardian tracker link with your trusted contact below.")

    t_plan, t_dates, t_contacts, t_tips = st.tabs([
        "🛡️ 1. Activate Guardian",
        "📍 2–4. Live Check-Ins & Feedback",
        "👪 Trusted Contacts",
        "💡 Guardian Protocol",
    ])

    contacts, _ = api("GET", "/safety/contacts")
    contacts = contacts or []
    arrived_set = st.session_state.setdefault("guardian_arrived", set())
    feedback_store = st.session_state.setdefault("date_feedback", {})

    with t_plan:
        conns, _ = api("GET", "/connections")
        if not conns:
            st.info("Once you have a mutual Soul Match, activate Guardian for your date here.")
        else:
            names = {f"{c['name']}": c["user_id"] for c in conns}
            idx = next((i for i, v in enumerate(names.values()) if v == ctx.get("match_id")), 0)
            who = st.selectbox("Who are you meeting?", list(names), index=idx)
            place = st.text_input(
                "Partner Venue (Public places only)",
                value=ctx.get("place", ""),
                max_chars=120,
                placeholder="e.g. Filter-Coffee Crawl — Mylapore",
            )
            now = datetime.now(LOCAL_TZ)
            c1, c2, c3 = st.columns(3)
            d = c1.date_input("Date", value=now.date(), min_value=now.date())
            t = c2.time_input("Start time", value=(now + timedelta(hours=1)).time().replace(second=0, microsecond=0))
            hours = c3.selectbox("Expected duration", [1, 1.5, 2, 3, 4], index=1, format_func=lambda h: f"{h} hrs")
            code_word = st.text_input("Silent Code Word (optional)", value="Filter Kaapi", max_chars=40,
                                      help="Saying or tapping your code word triggers a silent Guardian check-in call.")
            chosen = st.multiselect("Trusted contacts notified on escalation", [c["name"] for c in contacts])
            if not contacts:
                st.caption("Tip: Add a trusted friend or parent in the Trusted Contacts tab.")
            if st.button("🛡️ Share Venue & Activate Guardian", type="primary", disabled=not place.strip()):
                start = datetime.combine(d, t, tzinfo=LOCAL_TZ)
                data, err = api("POST", "/safety/dates", json={
                    "match_id": names[who], "place": place.strip(), "starts_at": start.isoformat(),
                    "expected_end": (start + timedelta(hours=hours)).isoformat(),
                    "contact_ids": [c["id"] for c in contacts if c["name"] in chosen]})
                if err:
                    st.error(err)
                else:
                    st.session_state["last_code_word"] = code_word.strip() or "Filter Kaapi"
                    st.success("Step 1 Complete: Venue & time shared with Guardian! Open **2–4. Live Check-Ins** on arrival.")
                    st.code(data["tracker_link"], language=None)

    with t_dates:
        dates, err = api("GET", "/safety/dates")
        if err:
            st.error(err)
        open_dates = [x for x in (dates or []) if x["status"] in ("planned", "active", "alert")]
        past = [x for x in (dates or []) if x["status"] in ("safe", "cancelled")]
        if not open_dates:
            st.info("No active Guardian sessions. Activate one in the first tab.")
        for x in open_dates:
            kind, label = STATUS_STYLE[x["status"]]
            i = x["id"]
            is_arrived = i in arrived_set or x["status"] == "active"
            step_banner = (
                "1️⃣ **Before** ✅ → 2️⃣ **Arrival** ⏳ → 3️⃣ **Mid-Date** → 4️⃣ **Home Safe**"
                if x["status"] == "planned"
                else "1️⃣ **Before** ✅ → 2️⃣ **Arrival** ✅ → 3️⃣ **Mid-Date** 🟢 → 4️⃣ **Home Safe**"
            )
            st.caption(step_banner)
            lines = [f"Meeting {x['match_first_name']} · {fmt(x['starts_at'])} to {fmt(x['expected_end'])}"]
            if x["status"] == "active":
                lines.append(f"Mid-date check-in window open until {fmt(x['alert_at'])}.")
            html(ui.status_card(kind, f"{label}: {x['place']}", *lines))

            if x["status"] == "planned":
                a, b, _ = st.columns([2, 1, 1])
                if a.button("📍 2. I've Arrived at Venue", key=f"start_{i}", type="primary"):
                    _, e = api("POST", f"/safety/dates/{i}/start")
                    if e:
                        st.error(e)
                    else:
                        arrived_set.add(i)
                        st.rerun()
                if b.button("Cancel", key=f"cancel_{i}"):
                    _, e = api("POST", f"/safety/dates/{i}/cancel")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
            elif x["status"] == "active":
                a, b, c = st.columns(3)
                if a.button("👍 3. Mid-Date: All Good", key=f"chk_{i}"):
                    _, e = api("POST", f"/safety/dates/{i}/checkin", json={"extend_minutes": 30})
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
                if b.button("🏠 4. Home Safe", key=f"safe_{i}", type="primary"):
                    _, e = api("POST", f"/safety/dates/{i}/safe")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()
                cw = st.session_state.get("last_code_word", "Filter Kaapi")
                if st.session_state.get(f"sos_pending_{i}"):
                    st.error(f"Trigger Guardian escalation (call you → trusted contact → 112)?")
                    y, n = st.columns(2)
                    if y.button("YES, Need Help Now", key=f"sos_confirm_{i}"):
                        data, e = api("POST", f"/safety/dates/{i}/sos")
                        st.session_state.pop(f"sos_pending_{i}", None)
                        if e:
                            st.error(e)
                        else:
                            st.warning("🚨 Guardian escalated! Calling you & notifying trusted contacts immediately.")
                    if n.button("Cancel", key=f"sos_no_{i}"):
                        st.session_state.pop(f"sos_pending_{i}", None)
                        st.rerun()
                elif c.button(f"🆘 Need Help / Code Word ({cw})", key=f"sos_{i}"):
                    st.session_state[f"sos_pending_{i}"] = True
                    st.rerun()
            elif x["status"] == "alert":
                if st.button("🏠 4. I'm Home Safe Now", key=f"safe_{i}", type="primary"):
                    _, e = api("POST", f"/safety/dates/{i}/safe")
                    if e:
                        st.error(e)
                    else:
                        st.rerun()

            tlink = x.get("tracker_link", "")
            if "track=" in tlink:
                tok = tlink.split("track=", 1)[1].split("&", 1)[0]
                st.link_button("👁️ Open Live Guardian Screen (Trusted Contact View)", f"?track={tok}")

        if past:
            st.divider()
            st.subheader("⭐ Step 6: Post-Date & Partner Venue Feedback")
            for x in past:
                did = x["id"]
                st.write(f"**{STATUS_STYLE[x['status']][1]}** · {x['place']} · {fmt(x['starts_at'])}")
                if x["status"] == "safe":
                    if did in feedback_store:
                        fb = feedback_store[did]
                        st.success(f"Feedback recorded: {fb['rating']}/5 ⭐ · Felt safe: {fb['safe']} · \"{fb['note']}\"")
                    else:
                        with st.expander(f"Rate your date & venue ({x['place']})", expanded=True):
                            rating = st.slider("Venue & date experience", 1, 5, 5, key=f"fb_rate_{did}")
                            felt_safe = st.radio("Did you feel safe at this partner venue?", ["Yes, completely", "Mostly", "No"], horizontal=True, key=f"fb_safe_{did}")
                            note = st.text_input("Quick feedback for Chance & venue", value="Great public atmosphere and easy check-in!", key=f"fb_note_{did}")
                            if st.button("Submit Feedback", key=f"fb_btn_{did}", type="primary"):
                                feedback_store[did] = {"rating": rating, "safe": felt_safe, "note": note}
                                st.rerun()

    with t_contacts:
        st.markdown("Trusted contacts receive automatic escalation if you miss a Guardian check-in.")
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
            ok = st.checkbox("This person knows I'm adding them as my Guardian backup contact.")
            if st.form_submit_button("Add Trusted Contact", type="primary"):
                if not ok:
                    st.error("Please confirm they agree to be contacted.")
                else:
                    _, e = api("POST", "/safety/contacts", json={"name": name, "email": email or None, "phone": phone or None})
                    if e:
                        st.error(e)
                    else:
                        st.rerun()

    with t_tips:
        st.markdown(
            "**Chance 4-Moment Guardian Escalation Protocol:**\n"
            "1. **Before:** Partner venue & date window shared with Guardian.\n"
            "2. **Arrival:** Confirm you reached the public venue safely.\n"
            "3. **Mid-Date:** One-tap check-in or silent **Code Word**.\n"
            "4. **After:** Confirm you are home safe.\n\n"
            "*If you miss a check-in: Guardian calls you first → calls your trusted contact → escalates to local emergency services (112).*"
        )


# ------------------------------------------------------------------ my values
def values_page(me):
    html(ui.hero("My Values", "Answer honestly — Chance matches on shared values before photos.", mini=True))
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
    if st.button("💾 Save My Values", type="primary"):
        data, err = api("PUT", "/me/answers", json={"answers": new_answers, "importance": new_importance})
        if err:
            st.error(err)
        else:
            st.success(f"Saved {data['answered']}/{data['total']} values answers. Head to Discover!")


# ------------------------------------------------------------------ Soul Mode + AI settings
def soul_mode_page(me):
    html(ui.hero("Soul Mode (No-Face First)", "Values before faces — photos unlock only when both agree", mini=True))
    soul_on = st.toggle(
        "🫧 Keep Soul Mode ON (Hide photos in Discover & Soul Matches until both opt in)",
        value=st.session_state.get("soul_mode_on", True),
    )
    st.session_state["soul_mode_on"] = soul_on
    if soul_on:
        st.success("Soul Mode is ACTIVE. Profiles show values, prompts, and compatibility — no photos upfront.")
    else:
        st.info("Soul Mode is paused for preview.")

    st.divider()
    st.subheader("🪞 Optional Privacy-First Facial Resemblance Tie-Breaker")
    st.caption("Your photo is analyzed in RAM and never saved; only an encrypted numeric fingerprint is kept.")
    status, err = api("GET", "/me/face")
    if err:
        st.error(err)
        return
    if status["enrolled"]:
        st.success(f"Encrypted resemblance fingerprint is ON (since {status['consent_at'][:10]}).")
        if st.button("Delete my face data and turn off"):
            _, err = api("DELETE", "/me/face")
            if err:
                st.error(err)
            else:
                st.rerun()
        st.divider()
    consent = st.checkbox("I consent to my photo being processed in memory into an encrypted numeric fingerprint.")
    photo = st.file_uploader("Upload solo front-facing photo (optional)", type=["jpg", "jpeg", "png"])
    if st.button("Enable Encrypted Resemblance", type="primary", disabled=not (consent and photo)):
        data, err = api("POST", "/me/face", files={"photo": (photo.name, photo.getvalue(), photo.type or "image/jpeg")},
                        data={"consent": "true"})
        if err:
            st.error(err)
        else:
            st.success("Done. Your photo was analyzed in memory and discarded.")
            st.rerun()


def ai_page(me):
    html(ui.hero("AI Coach Settings", "Privacy-first match coaching powered by anonymous values", mini=True))
    if not me.get("ai_available"):
        st.info("The AI helper isn't set up on this server yet.")
        return
    st.markdown("Chance's AI Coach explains **why you matched**, highlights **shared values**, and suggests "
                "**prompt-based openers** without ever seeing your name, email, or photos.")
    if me.get("ai_opt_in"):
        st.success("AI Coach is ON.")
        if st.button("Turn off and delete saved suggestions"):
            _, err = api("PUT", "/me/ai", json={"enabled": False})
            if err:
                st.error(err)
            else:
                st.rerun()
    else:
        agree = st.checkbox("I agree to anonymous values answers being sent to generate match insights.")
        if st.button("Turn on AI Coach", type="primary", disabled=not agree):
            _, err = api("PUT", "/me/ai", json={"enabled": True})
            if err:
                st.error(err)
            else:
                st.rerun()


def concierge_page(me):
    html(ui.hero("Chance Concierge", "Update your values via chat, plan Chennai partner dates, or prep for Guardian", mini=True))
    if not me.get("adk_available"):
        st.info("The ADK Concierge isn't enabled on this server yet.")
        return
    if not me.get("ai_opt_in"):
        st.warning("Turn on **🤖 AI Coach Settings** in the sidebar first to use the Chance Concierge.")
        return

    sid = st.session_state.setdefault("adk_session_id", f"u{me['id']}_chat")
    default_greeting = (
        "Hi! Welcome to **Chance**. I can update your values profile via conversation, suggest verified "
        "Chennai partner-venue dates (Mylapore, Besant Nagar, Adyar), or help you navigate differences with a Soul Match."
    )
    history = st.session_state.setdefault("adk_messages", [{"role": "assistant", "content": default_greeting}])

    with st.expander("⚡ Stage Demo Prompts (1-click to run ADK tools)", expanded=True):
        c1, c2 = st.columns(2)
        if c1.button("🧭 Set my values via chat", key="adk_chip_1", use_container_width=True):
            st.session_state["pending_adk_prompt"] = (
                "I prefer quiet weekends at home, I'm a strict vegetarian, and saving money is very important to me. "
                "Can you map these to my Chance values profile and save them?"
            )
            st.rerun()
        if c2.button("📍 Chennai partner date plan", key="adk_chip_2", use_container_width=True):
            st.session_state["pending_adk_prompt"] = (
                "Suggest 3 safe, public first-date plans in Chennai (Mylapore, Besant Nagar, or Adyar) under Rs 800 per person for two people who love coffee, books, and quiet walks."
            )
            st.rerun()
        c3, c4 = st.columns(2)
        if c3.button("⚖️ Coach me on match friction", key="adk_chip_3", use_container_width=True):
            st.session_state["pending_adk_prompt"] = (
                "I matched 86% with someone in Soul Mode on family and finances, but we differ on weekend social energy. "
                "How should we talk about that before revealing photos?"
            )
            st.rerun()
        if c4.button("🗑️ Reset chat", key="adk_reset", use_container_width=True):
            st.session_state["adk_session_id"] = f"u{me['id']}_chat_{int(datetime.now().timestamp())}"
            st.session_state["adk_messages"] = [{"role": "assistant", "content": default_greeting}]
            st.rerun()

    for msg in history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    typed = st.chat_input("Ask Chance Concierge for date plans, or update your values...")
    prompt = st.session_state.pop("pending_adk_prompt", None) or typed
    if prompt:
        history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Running Chance Concierge…"):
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
    P_SOUL: soul_mode_page,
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
        st.caption("🫧 Soul Mode: ON · Free for women")
        html(ui.H(f'<div class="mn-row">{ui.avatar(me["name"], me["id"], 46)}<div><b>{ui.esc(me["name"])}</b>'
                  f'<div class="mn-tag">{me["answered"]}/{me["total"]} values answered</div></div></div>'))
        st.progress(me["answered"] / me["total"])
        page = st.radio("Menu", list(pages), key="nav", label_visibility="collapsed")
        if st.button("Log out"):
            st.session_state.pop("token", None)
            st.rerun()
    pages[page](me)


main()
