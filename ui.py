"""
Look & feel for Chance: CSS, hero art and small HTML components (Black / Dark theme).

SECURITY: every piece of user-provided text goes through esc() before it is placed in HTML.
All components return a single-line HTML string (no blank lines, no indentation), which is what
Streamlit's markdown needs to treat the block as raw HTML.
"""
from __future__ import annotations
import base64, glob, html, os

from branding import APP_NAME, APP_TAGLINE

ROSE, CORAL, WINE = "#ff3d6e", "#ff7a59", "#fff4f7"


def esc(x) -> str:
    return html.escape(str(x), quote=True).replace("\n", " ").replace("\r", " ")


def H(s: str) -> str:
    """Collapse a multi-line HTML template into one line."""
    return "".join(line.strip() for line in s.strip().splitlines())


AVATAR_GRADIENTS = [
    ("#ff3d6e", "#ff9a5a"), ("#8e2de2", "#ff6fb5"), ("#00c6ff", "#7b61ff"), ("#f7971e", "#ff5e62"),
    ("#11998e", "#38ef7d"), ("#fc5c7d", "#6a82fb"), ("#f953c6", "#b91d73"), ("#ff8a00", "#e52e71"),
]
KIND_GRADIENTS = {
    "outdoor": ("#4facfe", "#00f2fe"), "spiritual": ("#f6d365", "#fda085"), "culture": ("#a18cd1", "#fbc2eb"),
    "nature": ("#43e97b", "#38f9d7"), "mall": ("#ff9a9e", "#fad0c4"), "food": ("#ffb347", "#ffcc33"),
    "walk": ("#fbc2eb", "#a6c1ee"), "idea": ("#ff9a8b", "#ff6a88"),
}

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap');
:root{--rose:#ff3d6e;--coral:#ff7a59;--wine:#fff4f7;--card:#111115;--border:rgba(255,61,110,.24);--muted:#b396a4;}
html, body, [class*="css"], .stApp{font-family:'Poppins',system-ui,sans-serif;color:#f5eef2;}
.stApp{background:radial-gradient(1100px 480px at 85% -10%,rgba(255,61,110,.16) 0%,transparent 60%),radial-gradient(900px 480px at -10% 30%,rgba(255,122,89,.10) 0%,transparent 55%),#000000;}
#MainMenu, footer{visibility:hidden;} header[data-testid="stHeader"]{background:transparent;}
.block-container{padding-top:1.6rem;max-width:1000px;}
h1,h2,h3{font-family:'Playfair Display',Georgia,serif !important;color:#fff4f7 !important;letter-spacing:.2px;}
p, label, .stMarkdown, .stCaption{color:#e6d8df;}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0e050e 0%,#2b0f26 55%,#4f183a 100%);border-right:1px solid rgba(255,61,110,.2);}
[data-testid="stSidebar"] *{color:#fff !important;}
[data-testid="stSidebar"] [role="radiogroup"] label{background:rgba(255,255,255,.06);border-radius:14px;padding:8px 12px;margin-bottom:6px;transition:all .2s;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:rgba(255,255,255,.15);transform:translateX(3px);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:linear-gradient(90deg,#ff3d6e,#ff7a59);box-shadow:0 6px 18px rgba(255,61,110,.45);}
.stButton>button,.stLinkButton>a,.stDownloadButton>button{border-radius:999px;border:1.5px solid rgba(255,61,110,.4);background:#141419;color:#fff4f7;font-weight:600;padding:.45rem 1.1rem;transition:all .2s;box-shadow:0 3px 12px rgba(0,0,0,.5);}
.stButton>button:hover,.stLinkButton>a:hover{border-color:var(--rose);color:#ff7a98;background:#1c161b;transform:translateY(-1px);box-shadow:0 8px 20px rgba(255,61,110,.25);}
.stButton>button:disabled{opacity:.45;border-color:#2a2428;color:#7a6871;}
.stButton>button[kind="primary"],button[data-testid="stBaseButton-primary"]{background:linear-gradient(135deg,#ff3d6e,#ff7a59);color:#fff !important;border:none;box-shadow:0 8px 22px rgba(255,61,110,.4);}
.stButton>button[kind="primary"]:hover,button[data-testid="stBaseButton-primary"]:hover{filter:brightness(1.08);color:#fff !important;}
[class*="st-key-sos"] button{background:linear-gradient(135deg,#d90429,#ff5a5f) !important;color:#fff !important;border:none !important;box-shadow:0 8px 22px rgba(217,4,41,.45) !important;}
.stTabs [data-baseweb="tab-list"]{gap:6px;}
.stTabs [data-baseweb="tab"]{border-radius:999px;background:#141419;color:#e6d8df;padding:6px 16px;border:1px solid rgba(255,61,110,.28);}
.stTabs [aria-selected="true"]{background:linear-gradient(135deg,#ff3d6e,#ff7a59);color:#fff !important;border-color:transparent;}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"]{display:none;}
.stTextInput input,.stNumberInput input,.stTextArea textarea,div[data-baseweb="select"]>div{border-radius:14px !important;background-color:#141419 !important;color:#fff4f7 !important;border-color:rgba(255,61,110,.3) !important;}
[data-testid="stExpander"]{background:#0d0d11;border:1px solid rgba(255,61,110,.22);border-radius:18px;}
[data-testid="stForm"]{background:#0b0b0f;border:1px solid rgba(255,61,110,.22);border-radius:22px;padding:18px;}
.mn-logo{font-family:'Playfair Display',serif;font-weight:700;font-size:30px;line-height:1;background:linear-gradient(90deg,#ff3d6e,#ff9a5a);-webkit-background-clip:text;background-clip:text;color:transparent !important;-webkit-text-fill-color:transparent;}
.mn-logo.light{background:linear-gradient(90deg,#fff,#ffd3df);-webkit-background-clip:text;background-clip:text;}
.mn-tag{font-size:12px;opacity:.82;letter-spacing:.4px;color:#d6c2cc;}
.mn-hero{position:relative;overflow:hidden;border-radius:34px;padding:46px 44px;color:#fff;background:linear-gradient(135deg,#ff3d6e 0%,#ff6a5a 55%,#ffb36b 100%);box-shadow:0 24px 60px rgba(255,61,110,.32);margin-bottom:22px;display:flex;align-items:center;gap:20px;flex-wrap:wrap;}
.mn-hero.photo{background-size:cover;background-position:center;}
.mn-hero h1{font-size:46px;line-height:1.08;margin:0 0 10px;color:#fff !important;text-shadow:0 2px 14px rgba(0,0,0,.22);}
.mn-hero p{font-size:17px;opacity:.96;margin:0;max-width:520px;color:#fff !important;}
.mn-hero .txt{flex:1 1 320px;position:relative;z-index:2;}
.mn-hero .art{flex:0 0 260px;position:relative;z-index:2;}
.mn-hero.mini{padding:26px 30px;border-radius:26px;} .mn-hero.mini h1{font-size:30px;margin-bottom:4px;} .mn-hero.mini p{font-size:14px;}
.mn-fh{position:absolute;color:#fff;opacity:.22;animation:mnfloat 9s ease-in-out infinite;pointer-events:none;user-select:none;}
@keyframes mnfloat{0%{transform:translateY(30px) rotate(-8deg)}50%{transform:translateY(-26px) rotate(10deg)}100%{transform:translateY(30px) rotate(-8deg)}}
@keyframes mnbeat{0%,100%{transform:scale(1)}45%{transform:scale(1.1)}}
.mn-beat{animation:mnbeat 1.6s ease-in-out infinite;transform-origin:center;}
.mn-card{position:relative;background:var(--card);border-radius:26px;padding:20px 22px;margin:14px 0 8px;border:1px solid var(--border);box-shadow:0 12px 34px rgba(0,0,0,.65);transition:transform .2s,box-shadow .2s,border-color .2s;}
.mn-card:hover{transform:translateY(-3px);border-color:rgba(255,61,110,.5);box-shadow:0 18px 40px rgba(255,61,110,.18);}
.mn-card.match{border:2px solid transparent;background:linear-gradient(#111115,#111115) padding-box,linear-gradient(135deg,#ff3d6e,#ffb36b) border-box;}
.mn-ribbon{position:absolute;top:-12px;right:22px;background:linear-gradient(135deg,#ff3d6e,#ff7a59);color:#fff;font-size:12px;font-weight:600;padding:5px 14px;border-radius:999px;box-shadow:0 6px 16px rgba(255,61,110,.45);}
.mn-row{display:flex;align-items:center;gap:16px;}
.mn-avatar{flex:0 0 auto;display:flex;align-items:center;justify-content:center;border-radius:50%;color:#fff;font-weight:700;box-shadow:0 8px 20px rgba(0,0,0,.45);border:3px solid #1e1e24;}
.mn-avatar.soul{background:radial-gradient(circle at 30% 30%,rgba(255,61,110,.45),rgba(20,20,28,.95)) !important;border:2px dashed rgba(255,154,90,.65);backdrop-filter:blur(8px);}
.mn-name{font-family:'Playfair Display',serif;font-size:22px;font-weight:700;color:#fff4f7;}
.mn-sub{font-size:13px;color:var(--muted);}
.mn-ring{--p:70;flex:0 0 auto;width:74px;height:74px;border-radius:50%;display:grid;place-items:center;background:conic-gradient(var(--rose) calc(var(--p)*1%),#2a1c24 0);}
.mn-ring>span{width:58px;height:58px;border-radius:50%;background:#111115;display:grid;place-items:center;font-weight:700;color:#ff6b8e;font-size:17px;}
.mn-chip{display:inline-block;padding:4px 12px;border-radius:999px;font-size:12.5px;margin:6px 6px 0 0;font-weight:500;}
.mn-chip.good{background:rgba(31,179,107,.16);color:#6ee7b7;border:1px solid rgba(31,179,107,.3);}
.mn-chip.warn{background:rgba(245,158,11,.16);color:#fcd34d;border:1px solid rgba(245,158,11,.3);}
.mn-chip.love{background:rgba(255,61,110,.18);color:#ff8fab;border:1px solid rgba(255,61,110,.32);}
.mn-chip.info{background:rgba(139,92,246,.18);color:#c4b5fd;border:1px solid rgba(139,92,246,.32);}
.mn-chip.grey{background:#1f1c20;color:#c7b8c0;border:1px solid #332d33;}
.mn-details summary{cursor:pointer;font-size:13px;color:#ff6b8e;font-weight:600;margin-top:12px;}
.mn-bar{height:8px;background:#261a21;border-radius:99px;overflow:hidden;margin:3px 0 9px;} .mn-bar>i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#ff3d6e,#ff9a5a);}
.mn-barlabel{font-size:12.5px;color:#cbb6c0;display:flex;justify-content:space-between;margin-top:6px;}
.mn-feature{background:rgba(17,17,21,.92);backdrop-filter:blur(6px);border-radius:24px;padding:20px;border:1px solid var(--border);box-shadow:0 10px 28px rgba(0,0,0,.55);height:100%;}
.mn-feature .ic{font-size:30px;margin-bottom:6px;} .mn-feature b{font-size:16px;color:#fff4f7;} .mn-feature p{font-size:13.5px;color:var(--muted);margin:4px 0 0;}
.mn-place{border-radius:24px;overflow:hidden;background:var(--card);border:1px solid var(--border);box-shadow:0 12px 30px rgba(0,0,0,.6);margin:12px 0 6px;}
.mn-place .banner{height:96px;display:flex;align-items:center;justify-content:center;font-size:46px;position:relative;}
.mn-place .price{position:absolute;right:12px;top:10px;background:rgba(10,10,14,.85);color:#fff4f7;border:1px solid rgba(255,255,255,.15);font-size:12px;font-weight:600;padding:3px 10px;border-radius:999px;}
.mn-place .partner{position:absolute;left:12px;top:10px;background:rgba(31,179,107,.92);color:#041b10;font-size:11px;font-weight:700;padding:3px 10px;border-radius:999px;}
.mn-place .body{padding:14px 18px 16px;} .mn-place h4{margin:0 0 2px;font-family:'Playfair Display',serif;font-size:19px;color:#fff4f7;}
.mn-place p{font-size:13.5px;color:var(--muted);margin:6px 0 0;}
.mn-status{border-radius:22px;padding:18px 22px;margin:10px 0;border-left:8px solid;}
.mn-status.ok{background:#0d2118;border-color:#1fb36b;color:#86efac;} .mn-status.wait{background:#10192b;border-color:#4b7bec;color:#93c5fd;}
.mn-status.bad{background:#260e14;border-color:#e0314b;color:#fda4af;} .mn-status.off{background:#181619;border-color:#7a6b73;color:#d1c4ca;}
.mn-status h3{margin:0 0 4px;font-size:20px;color:inherit !important;} .mn-status p{margin:2px 0;font-size:14px;color:inherit !important;}
.mn-sos{background:linear-gradient(135deg,#190b10,#2a1017);border:1.5px dashed #e0314b;border-radius:20px;padding:12px 16px;color:#fda4af;font-size:14px;margin-bottom:12px;}
@media (max-width:700px){.mn-hero{padding:28px 22px}.mn-hero h1{font-size:32px}.mn-hero .art{display:none}}
"""

HEARTS = [(6, 70, 34, 0), (22, 12, 22, 2), (48, 80, 46, 4), (70, 18, 28, 1), (86, 62, 38, 3), (92, 8, 20, 5)]


def inject_css() -> str:
    return "<style>" + " ".join(l.strip() for l in CSS.strip().splitlines()) + "</style>"


def _hero_photo():
    for ext in ("jpg", "jpeg", "png", "webp"):
        for p in glob.glob(os.path.join(os.path.dirname(__file__), "assets", f"hero.{ext}")):
            mime = "jpeg" if ext in ("jpg", "jpeg") else ext
            try:
                return f"data:image/{mime};base64," + base64.b64encode(open(p, "rb").read()).decode()
            except OSError:
                return None
    return None


HERO_ART = H("""
<svg viewBox="0 0 260 220" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Two overlapping circles with a heart">
<defs><linearGradient id="g1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset="1" stop-color="#ffd3df" stop-opacity=".85"/></linearGradient>
<linearGradient id="g2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffe7a8" stop-opacity=".9"/><stop offset="1" stop-color="#ffb36b" stop-opacity=".8"/></linearGradient></defs>
<circle cx="98" cy="110" r="72" fill="url(#g1)"/><circle cx="162" cy="110" r="72" fill="url(#g2)"/>
<g class="mn-beat"><path d="M130 160 C86 126 84 96 104 86 C117 80 127 87 130 96 C133 87 143 80 156 86 C176 96 174 126 130 160Z" fill="#ff3d6e" stroke="#fff" stroke-width="4"/></g>
<circle cx="40" cy="40" r="5" fill="#fff" opacity=".9"/><circle cx="226" cy="60" r="4" fill="#fff" opacity=".8"/><circle cx="214" cy="190" r="6" fill="#fff" opacity=".7"/><circle cx="30" cy="170" r="4" fill="#fff" opacity=".8"/>
<path d="M232 22l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill="#fff"/><path d="M22 96l2 6 6 2-6 2-2 6-2-6-6-2 6-2z" fill="#fff" opacity=".9"/>
</svg>""")


def logo(light: bool = False) -> str:
    return H(f'<div class="mn-logo{" light" if light else ""}">💞 {esc(APP_NAME)}</div><div class="mn-tag">{esc(APP_TAGLINE)}</div>')


def hero(title: str, subtitle: str, mini: bool = False, art: bool = True) -> str:
    photo = None if mini else _hero_photo()
    style = (f' style="background-image:linear-gradient(135deg,rgba(255,61,110,.78),rgba(255,122,89,.62)),url({photo})"'
             if photo else "")
    hearts = "".join(f'<span class="mn-fh" style="left:{x}%;top:{y}%;font-size:{s}px;animation-delay:{d}s">♥</span>'
                     for x, y, s, d in HEARTS)
    art_html = f'<div class="art">{HERO_ART}</div>' if (art and not mini) else ""
    return H(f'<div class="mn-hero{" mini" if mini else ""}{" photo" if photo else ""}"{style}>{hearts}'
             f'<div class="txt"><h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div>{art_html}</div>')


def initials(name: str) -> str:
    parts = [p for p in str(name).split() if p]
    return (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper() if parts else "?"


def avatar(name: str, seed: int = 0, size: int = 64, soul_hidden: bool = False) -> str:
    if soul_hidden:
        return (f'<div class="mn-avatar soul" style="width:{size}px;height:{size}px;font-size:{int(size * .40)}px"'
                f' title="Soul Mode ON — Photo hidden until mutual reveal">🫧</div>')
    a, b = AVATAR_GRADIENTS[int(seed) % len(AVATAR_GRADIENTS)]
    return (f'<div class="mn-avatar" style="width:{size}px;height:{size}px;font-size:{int(size * .36)}px;'
            f'background:linear-gradient(135deg,{a},{b})">{esc(initials(name))}</div>')


def ring(pct: float) -> str:
    p = max(0, min(100, int(round(float(pct)))))
    return f'<div class="mn-ring" style="--p:{p}"><span>{p}%</span></div>'


def chips(items, kind: str = "good", prefix: str = "") -> str:
    return "".join(f'<span class="mn-chip {esc(kind)}">{prefix}{esc(i)}</span>' for i in items)


def bars(dims: dict) -> str:
    out = []
    for name, pct in sorted(dims.items(), key=lambda x: -x[1]):
        p = max(0, min(100, int(round(float(pct)))))
        out.append(f'<div class="mn-barlabel"><span>{esc(str(name).title())}</span><span>{p}%</span></div>'
                   f'<div class="mn-bar"><i style="width:{p}%"></i></div>')
    return "".join(out)


def profile_card(name, age, city, score, seed=0, reasons=(), friction=(), resemblance=None, dims=None,
                 ribbon=None, extra_line="") -> str:
    soul_hidden = bool(ribbon and "Photo Hidden" in str(ribbon))
    res_chip = (chips([f"{str(resemblance).title()} facial resemblance"], "info", "🪞 ") if resemblance else "")
    details = (f'<details class="mn-details"><summary>See the breakdown</summary>{bars(dims)}</details>' if dims else "")
    rib = f'<div class="mn-ribbon">{esc(ribbon)}</div>' if ribbon else ""
    sub = f"{esc(str(city).title())}" + (f" · {esc(extra_line)}" if extra_line else "")
    return H(f'<div class="mn-card{" match" if ribbon else ""}">{rib}<div class="mn-row">{avatar(name, seed, soul_hidden=soul_hidden)}'
             f'<div style="flex:1"><div class="mn-name">{esc(name)}, {esc(age)}</div><div class="mn-sub">📍 {sub}</div></div>'
             f'{ring(score)}</div><div>{chips(reasons, "good", "✓ ")}{chips(friction, "warn", "△ ")}{res_chip}</div>{details}</div>')


def feature_card(icon: str, title: str, text: str) -> str:
    return H(f'<div class="mn-feature"><div class="ic">{esc(icon)}</div><b>{esc(title)}</b><p>{esc(text)}</p></div>')


def place_card(p: dict) -> str:
    a, b = KIND_GRADIENTS.get(p.get("kind", "idea"), KIND_GRADIENTS["idea"])
    emoji = p.get("emoji", "☕")
    price = p.get("price_label") or p.get("price") or ""
    area_val = p.get("neighborhood") or p.get("area") or ""
    area = f" · {esc(area_val)}" if area_val else ""
    best_time = p.get("vibe") or p.get("best_time") or p.get("category") or ""
    blurb = p.get("description") or p.get("blurb") or ""
    partner_badge = '<span class="partner">✅ Partner Venue</span>' if p.get("partner_venue") else ""
    price_badge = f'<span class="price">{esc(price)}</span>' if price else ""
    reasons = p.get("reasons") or []
    far = chips(["Far from the centre"], "grey", "🚗 ") if p.get("far") else ""
    return H(f'<div class="mn-place"><div class="banner" style="background:linear-gradient(135deg,{a},{b})">{partner_badge}{esc(emoji)}'
             f'{price_badge}</div><div class="body"><h4>{esc(p["name"])}</h4>'
             f'<div class="mn-sub">{esc(best_time)}{area}</div><p>{esc(blurb)}</p>'
             f'<div>{chips(reasons, "love", "♥ ")}{far}</div></div></div>')


def event_chip(e: dict) -> str:
    title = e.get("title") or e.get("name") or "Chance Event"
    when = e.get("when", "")
    where = f" · {e['where']}" if e.get("where") else ""
    blurb = e.get("blurb", "")
    tag_txt = e.get("tag") or ("Happening now" if e.get("happening_now") else "Partner Event")
    tag_kind = "good" if e.get("happening_now") else "info"
    blurb_html = f'<p style="margin:6px 0 0;font-size:13.5px;color:#b396a4">{esc(blurb)}</p>' if blurb else ""
    return H(f'<div class="mn-card" style="padding:14px 18px"><b>{esc(title)}</b><div class="mn-sub">{esc(when)}{esc(where)}</div>'
             f'{blurb_html}{chips([tag_txt], tag_kind, "🎉 ")}</div>')


def status_card(kind: str, title: str, *lines: str) -> str:
    body = "".join(f"<p>{esc(l)}</p>" for l in lines)
    return H(f'<div class="mn-status {esc(kind)}"><h3>{esc(title)}</h3>{body}</div>')


def sos_banner() -> str:
    return H('<div class="mn-sos"><b>Guardian 24/7 Emergency Protocol · Call 112</b> (national emergency). '
             'Police: 100 · Women Helpline: 1091 / 181.</div>')
