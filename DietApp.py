# DietApp.py
# Nutrition Lab — Modern Agency One-Pager (roomy PDF + stable editor)
# - Fast Add: SINGLE-SELECT dropdown (with “Custom…” to type any name)
# - Unit dropdown sits between Qty and Amount (override)
# - PDF shows **all** supplements (no “+ n more”)
# - Auto-fit chips with smart multi-column layout (1–4 cols) + adaptive font
#   -> prevents page spillover regardless of count
# - Larger canvas (17x11 in landscape), airier spacing, slimmer phase bars
# - Polished visuals: refined timeline, soft cards, footer meta, cleaner chips
# - Stable editor: typing in the table always saves; no “None” resets
# ------------------------------------------------------------------------------------------------------------

import io, math
from uuid import uuid4
from datetime import date, datetime, timedelta
import streamlit as st
import pandas as pd

# ---------- Safe string helpers ----------
def _to_clean_str(x):
    if x is None:
        return ""
    if isinstance(x, float):
        try:
            if math.isnan(x):
                return ""
        except Exception:
            pass
    try:
        if pd.isna(x):
            return ""
    except Exception:
        pass
    s = str(x).strip()
    return "" if s.lower() == "nan" else s

def _esc_html(s: str) -> str:
    s = str(s)
    return s.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def _ensure_df(df: pd.DataFrame | None) -> pd.DataFrame:
    """Guarantee a clean 3-column dataframe with string cells and no empty rows."""
    cols = ["Supplement","Dose / Instructions","Timing"]
    if df is None or not isinstance(df, pd.DataFrame):
        return pd.DataFrame(columns=cols)
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    for c in cols:
        df[c] = df[c].map(_to_clean_str)
    df = df[~((df["Supplement"]=="") & (df["Dose / Instructions"]=="") & (df["Timing"]==""))]
    df = df[cols].reset_index(drop=True)
    return df

# Amount formatting
def _fmt_amount(qty, unit):
    try:
        q = float(qty)
    except Exception:
        return ""
    if q <= 0: return ""
    u = (unit or "").strip().replace("(s)","")
    metric = {"g","mg","mcg","mL","IU"}
    if u in metric:
        return f"{q:g} {u}"
    if abs(q - 1.0) < 1e-9:
        return f"{int(q) if float(q).is_integer() else q} {u}"
    return f"{q:g} {u}s"

# ---------- Optional deps (PDF) ----------
try:
    from reportlab.lib import colors
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Flowable, Spacer
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfmetrics import stringWidth
    HAVE_REPORTLAB = True
except Exception:
    HAVE_REPORTLAB = False

# ============================ WEB (PDF is source of truth) ============================
# No emoji icon
st.set_page_config(page_title="Nutrition Lab", page_icon=None, layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@400;600;700&display=swap');
:root{
  --bg:#0a0f14; --panel:#0e141b; --ink:#eef4f8; --muted:#9fb1c4; --line:#1b2733;
  --chip:#0f1b28; --chipStroke:#243646; --accent:#20E0C1; --accent2:#19b7e0;
}
*{font-family:'Sora',sans-serif;}
html, body, [data-testid="stAppViewContainer"]{
  background: radial-gradient(1200px 800px at 12% -12%, #0e1722 0%, var(--bg) 40%, #070b11 100%);
  color: var(--ink);
}
[data-testid="stSidebar"]{
  background: linear-gradient(180deg, rgba(8,12,18,.75), rgba(10,14,20,.45));
  border-right:1px solid var(--line);
}
.panel{
  background: linear-gradient(180deg, rgba(16,24,38,.55), rgba(12,18,28,.35));
  backdrop-filter: blur(14px);
  border:1px solid var(--line); border-radius:22px; padding:26px;
  box-shadow: 0 16px 56px rgba(0,0,0,.48);
  margin-bottom: 22px;
}
.small{font-size:13px;color:var(--muted)}
.badges{display:flex;flex-wrap:wrap;gap:10px;margin:.5rem 0 1.1rem;}
.badge{
  background:rgba(32,224,193,.08); border:1px solid #1b403b; color:#cfeee8;
  padding:8px 12px; border-radius:999px; font-size:12.5px; letter-spacing:.2px;
}
hr.clean {
  border: none; height: 1px; background: linear-gradient(90deg, transparent, #243646, transparent);
  margin: 16px 0 12px 0;
}
h1.title { font-size:28px; margin:0 0 2px 0; letter-spacing:.2px; }
.subtitle { margin-top:0; font-size:13px; color:var(--muted); }
</style>
""", unsafe_allow_html=True)

# Clean title (no emoji)
st.markdown("<h1 class='title'>Nutrition Lab</h1><p class='subtitle'>Sports nutrition plan builder for agencies</p>", unsafe_allow_html=True)

# ============================ TOP: NAME / META ============================
plan_id = st.session_state.get("plan_id") or str(uuid4())[:8]
st.session_state["plan_id"] = plan_id

colA, colB = st.columns([1.7, 1])
with colA:
    athlete_name = st.text_input("Athlete", key="athlete_name", placeholder="Type athlete name…")
with colB:
    st.text_input("Plan ID", value=plan_id, disabled=True)

# Personalization ribbon
sport_in   = st.session_state.get("sport_cached","Baseball")
height_in  = st.session_state.get("height_in_cached",73.0)
weight_lb  = st.session_state.get("weight_lb_cached",195.0)
body_fat   = st.session_state.get("body_fat_cached",15.0)
smm_lb     = st.session_state.get("smm_cached",90.0)

st.markdown(f"""
<div class='badges'>
  <div class='badge'>Athlete: {_esc_html(st.session_state.get('athlete_name','')) or '—'}</div>
  <div class='badge'>Sport: {_esc_html(sport_in)}</div>
  <div class='badge'>Height: {height_in} in</div>
  <div class='badge'>Weight: {weight_lb} lb</div>
  <div class='badge'>Body Fat: {body_fat}%</div>
  <div class='badge'>SMM: {smm_lb} lb</div>
</div>
<hr class="clean"/>
""", unsafe_allow_html=True)

# ============================ SIDEBAR OPTIONS ============================
st.sidebar.markdown("### Display Options")
opt_chip_style  = st.sidebar.checkbox("Chips in cards (web & PDF)", True)
opt_show_doses  = st.sidebar.checkbox("Show doses on chips", True)
opt_show_checks = st.sidebar.checkbox("Show checkboxes on chips", True)

st.session_state["chip_style_cached"] = opt_chip_style
st.session_state["show_doses_cached"] = opt_show_doses
st.session_state["show_checks_cached"] = opt_show_checks

st.session_state["sport_cached"] = st.sidebar.text_input("Sport", value=sport_in)
st.session_state["height_in_cached"] = st.sidebar.number_input("Height (inches)", 48.0, 100.0, height_in, 0.5)
st.session_state["weight_lb_cached"] = st.sidebar.number_input("Weight (lb)", 60.0, 600.0, weight_lb, 1.0)
st.session_state["body_fat_cached"] = st.sidebar.number_input("Body Fat (%)", 1.0, 60.0, body_fat, 0.5)
st.session_state["smm_cached"] = st.sidebar.number_input("Skeletal Muscle Mass (lb)", 20.0, 300.0, smm_lb, 0.5)

plan_payload = dict(
    plan_id = plan_id,
    athlete_name = st.session_state.get("athlete_name",""),
    sport = st.session_state["sport_cached"],
    height_in = st.session_state["height_in_cached"],
    weight_lb = st.session_state["weight_lb_cached"],
    body_fat_pct = st.session_state["body_fat_cached"],
    skeletal_muscle_lb = st.session_state["smm_cached"],
)

# ============================ PHASES EDITOR ============================
def weeks_between(d1, d2):
    if not d1 or not d2: return 1
    return max(1, math.ceil(((d2 - d1).days + 1) / 7))

num_phases = st.slider("Number of phases", 1, 8, 4)
tabs = st.tabs([f"Phase {i+1}" for i in range(num_phases)])

TIMING_OPTS = ["Anytime", "Morning", "Night", "Pre-workout", "Post-workout", "With meal"]
UNIT_OPTS = ["g", "mg", "mcg", "mL", "IU", "scoop(s)", "capsule(s)", "tablet(s)", "pill(s)", "drop(s)", "serving(s)", "Other…"]

for i in range(num_phases):
    st.session_state.setdefault(f"ph_start_{i}", date.today() + timedelta(weeks=3*i))
    st.session_state.setdefault(f"ph_end_{i}",   date.today() + timedelta(weeks=3*(i+1)) - timedelta(days=1))
    st.session_state.setdefault(f"ph_focus_{i}", ["Muscle Growth","Muscle Lax","Build it all tood","Finisher"][i % 4])
    st.session_state.setdefault(f"supp_df_{i}", pd.DataFrame(columns=["Supplement","Dose / Instructions","Timing"]))

BASE_SUPPLEMENTS = [
    "Creatine Monohydrate","Whey / Protein","Multivitamin","Vitamin D3",
    "Fish Oil (EPA/DHA)","Electrolytes","Beta-Alanine","Collagen",
    "Betaine Anhydrous","Citrulline Malate","Magnesium Glycinate",
    "Zinc Picolinate","Probiotic","Turmeric (Curcumin)"
]

for idx, tab in enumerate(tabs):
    with tab:
        cL, cR = st.columns([1.05, 1.55])
        with cL:
            st.markdown("<div class='panel'>", unsafe_allow_html=True)
            st.markdown("**Dates & Focus**")
            d1 = st.date_input("Start date", value=st.session_state[f"ph_start_{idx}"], key=f"start_{idx}")
            d2 = st.date_input("End date",   value=st.session_state[f"ph_end_{idx}"],   key=f"end_{idx}")
            st.session_state[f"ph_start_{idx}"] = d1
            st.session_state[f"ph_end_{idx}"]   = d2
            wks = weeks_between(d1, d2)
            focus = st.text_input("Focus / Notes (phase title on bar)", value=st.session_state[f"ph_focus_{idx}"], key=f"focus_{idx}")
            st.session_state[f"ph_focus_{idx}"] = focus
            st.caption(f"Weeks: **{wks}**")
            st.markdown("</div>", unsafe_allow_html=True)

        with cR:
            st.markdown("<div class='panel'>", unsafe_allow_html=True)
            st.markdown("**Supplements — fast input**")

            # --- DROPDOWN single-select (with optional Custom…) ---
            with st.form(key=f"add_form_{idx}", clear_on_submit=True):
                # Supplement | Qty | Unit | Amount text override | Timing
                c1, c2, c3, c4, c5 = st.columns([1.9, 0.8, 1.0, 1.3, 1.1])

                with c1:
                    sup_options = ["— Choose supplement —"] + BASE_SUPPLEMENTS + ["Custom…"]
                    sel = st.selectbox("Supplement", options=sup_options, index=0, key=f"sel_name_{idx}")
                    custom_name = ""
                    if sel == "Custom…":
                        custom_name = st.text_input("Custom supplement", key=f"custom_name_{idx}", placeholder="Type a name…")
                    add_name = ""
                    if sel and sel != "— Choose supplement —" and sel != "Custom…":
                        add_name = sel
                    elif sel == "Custom…":
                        add_name = custom_name

                with c2:
                    qty = st.number_input("Qty", min_value=0.0, step=0.5, format="%.2f", key=f"qty_{idx}")

                with c3:
                    unit = st.selectbox("Unit", UNIT_OPTS, index=0, key=f"unit_{idx}")
                    unit_custom = ""
                    if unit == "Other…":
                        unit_custom = st.text_input("Custom unit", key=f"unit_custom_{idx}")

                with c4:
                    custom_amount = st.text_input(
                        "Amount text (override)",
                        key=f"amt_text_{idx}",
                        placeholder="e.g., 1 scoop post-workout"
                    )

                with c5:
                    add_timing = st.selectbox("Timing", TIMING_OPTS, index=0, key=f"timing_{idx}")

                submitted = st.form_submit_button("Add row")

            if submitted:
                if not _to_clean_str(add_name):
                    st.error("Please choose (or type) a supplement name.")
                else:
                    amount_txt = _to_clean_str(custom_amount)
                    if not amount_txt:
                        final_unit = unit_custom if unit == "Other…" else unit
                        amount_txt = _fmt_amount(qty, final_unit)
                    df_cur = _ensure_df(st.session_state.get(f"supp_df_{idx}"))
                    df_cur.loc[len(df_cur)] = [
                        _to_clean_str(add_name),
                        _to_clean_str(amount_txt),
                        _to_clean_str(add_timing) or "Anytime"
                    ]
                    st.session_state[f"supp_df_{idx}"] = _ensure_df(df_cur)

            # --- Quick add for common items (optional) ---
            q1, q2, q3, q4 = st.columns([1.6, 0.9, 1.0, 1.3])
            with q1:
                sel_multi = st.multiselect("Quick add (multi-select)", options=BASE_SUPPLEMENTS, key=f"ms_{idx}")
            with q2:
                ms_qty = st.number_input("Qty (for all)", min_value=0.0, step=0.5, format="%.2f", key=f"ms_qty_{idx}")
            with q3:
                ms_unit = st.selectbox("Unit (for all)", UNIT_OPTS, index=0, key=f"ms_unit_{idx}")
            with q4:
                ms_timing = st.selectbox("Timing (for all)", TIMING_OPTS, index=0, key=f"ms_timing_{idx}")
            ms_unit_custom = ""
            if ms_unit == "Other…":
                ms_unit_custom = st.text_input("Custom unit (for all)", key=f"ms_unit_custom_{idx}")
            ms_custom_amount = st.text_input("Custom amount (all, overrides)", key=f"ms_custom_amount_{idx}")

            if st.button("➕ Add selected", key=f"add_ms_{idx}"):
                amount_txt_all = _to_clean_str(ms_custom_amount)
                if not amount_txt_all:
                    final_unit = ms_unit_custom if ms_unit == "Other…" else ms_unit
                    amount_txt_all = _fmt_amount(ms_qty, final_unit)
                df_cur = _ensure_df(st.session_state.get(f"supp_df_{idx}"))
                existing = {_to_clean_str(x).lower() for x in df_cur["Supplement"].tolist() if _to_clean_str(x)}
                for nm in sel_multi:
                    nm2 = _to_clean_str(nm)
                    if nm2 and nm2.lower() not in existing:
                        df_cur.loc[len(df_cur)] = [nm2, amount_txt_all, _to_clean_str(ms_timing) or "Anytime"]
                        existing.add(nm2.lower())
                st.session_state[f"supp_df_{idx}"] = _ensure_df(df_cur)

            # --------- EDITOR: always persists on Enter ----------
            st.markdown("**Edit table** (press **Enter** to commit; values persist)")
            editor_key = f"data_editor_{idx}"
            df_for_editor = _ensure_df(st.session_state.get(f"supp_df_{idx}")).copy()
            df_edit = st.data_editor(
                df_for_editor,
                num_rows="dynamic", use_container_width=True, hide_index=True,
                key=editor_key,
                column_config={
                    "Supplement": st.column_config.TextColumn(help="Click to edit name"),
                    "Dose / Instructions": st.column_config.TextColumn(help="e.g., 5 g daily; 2 capsules AM; Use Always"),
                    "Timing": st.column_config.SelectboxColumn(options=TIMING_OPTS, help="When to take it")
                }
            )
            if isinstance(df_edit, pd.DataFrame):
                st.session_state[f"supp_df_{idx}"] = _ensure_df(df_edit)
            else:
                st.session_state[f"supp_df_{idx}"] = _ensure_df(st.session_state.get(f"supp_df_{idx}"))

            st.markdown("</div>", unsafe_allow_html=True)

# ============================ BUILD PHASE OBJECTS ============================
phases = []
for i in range(num_phases):
    sdate = st.session_state[f"ph_start_{i}"]
    edate = st.session_state[f"ph_end_{i}"]
    df = _ensure_df(st.session_state.get(f"supp_df_{i}"))
    supps = []
    for _, r in df.iterrows():
        name_clean = _to_clean_str(r.get("Supplement", ""))
        if not name_clean: continue
        dose_clean = _to_clean_str(r.get("Dose / Instructions", ""))  # preserve exactly
        timing_clean = _to_clean_str(r.get("Timing", "Anytime")) or "Anytime"
        supps.append({"name": name_clean, "dose": dose_clean, "timing": timing_clean})
    phases.append({
        "phase": i+1,
        "start_date": sdate,
        "end_date": edate,
        "weeks": weeks_between(sdate, edate),
        "instructions": st.session_state[f"ph_focus_{i}"],
        "supplements": supps
    })
phases = sorted(phases, key=lambda p: p["start_date"])
for idx, p in enumerate(phases, start=1):
    p["phase"] = idx

# ============================ PDF — Modern Agency Layout (NO SPILLOVER) ============================
if HAVE_REPORTLAB:
    try:
        pdfmetrics.registerFont(TTFont("Sora", "Sora-Regular.ttf"))
        pdfmetrics.registerFont(TTFont("Sora-Bold", "Sora-SemiBold.ttf"))
        BASE_FONT = "Sora"; BOLD_FONT = "Sora-Bold"
    except Exception:
        BASE_FONT = "Helvetica"; BOLD_FONT = "Helvetica-Bold"

    class PlanOnePager(Flowable):
        def __init__(self, plan, phases, width, height,
                     chip_style=True, show_doses=True, show_checks=True):
            super().__init__()
            self.plan = plan; self.phases = phases
            self.width = width; self.height = height
            self.chip_style = chip_style; self.show_doses = show_doses; self.show_checks = show_checks

            # Layout metrics (roomy & clean)
            self.pad = 44
            self.header_h = 170
            self.timeline_gap = 60
            self.cards_gap = 70
            self.card_radius = 18
            self.font = BASE_FONT; self.font_b = BOLD_FONT

            # Chip styling (adaptive)
            self.chip_font = 11.6
            self.ch_lh = 34
            self.pad_x = 12; self.pad_y = 6
            self.gap = 10
            self.box_w = 11 if show_checks else 0
            self.gap_box = 7 if show_checks else 0

            self.card_top_pad = 22
            self.card_head_h = 74
            self.card_bot_pad = 30

            # drawing config
            self.col_gutter = 14  # space between chip columns

        def wrap(self, availW, availH): return (min(self.width, availW), min(self.height, availH))

        # --- Chip sizing helpers ---
        def _pill_w(self, txt):
            label_w = stringWidth(txt, self.font, self.chip_font)
            check_w = (self.box_w + self.gap_box) if self.show_checks else 0
            if self.chip_style:
                return 2*self.pad_x + check_w + label_w
            bullet_w = stringWidth("• ", self.font, self.chip_font) if not self.show_checks else 0
            return check_w + bullet_w + label_w

        def _rows_needed(self, items, max_w):
            if not items: return 0
            rows = 1; cur = 0.0
            for t in items:
                w = self._pill_w(t)
                if cur and (cur + w > max_w):
                    rows += 1; cur = 0.0
                cur += w + self.gap
            return rows

        def _split_into_columns(self, items, max_w_col, max_rows_allowed):
            """Greedy split: fill current column until rows would exceed allowance; then move to next."""
            cols = []
            cur = []
            cur_rows = 0
            for t in items:
                rows_with_t = self._rows_needed(cur + [t], max_w_col)
                if rows_with_t <= max_rows_allowed or not cur:
                    cur.append(t); cur_rows = rows_with_t
                else:
                    cols.append(cur); cur = [t]; cur_rows = self._rows_needed(cur, max_w_col)
                    if cur_rows > max_rows_allowed:
                        return None
            if cur:
                cols.append(cur)
            return cols

        def _best_layout_for(self, items, inner_w, avail_h):
            """Choose font size + number of columns (1..4) so everything fits within avail_h."""
            font_ladder = [(11.6,34),(11.0,32),(10.4,30),(9.8,28),(9.2,26),(8.6,24),(8.0,22),(7.6,21),(7.2,20)]
            for f, lh in font_ladder:
                self.chip_font, self.ch_lh = f, lh
                max_rows_allowed = max(1, int(avail_h // self.ch_lh))
                for ncols in range(1, 5):
                    total_w = inner_w - 34
                    col_w = (total_w - (ncols-1)*self.col_gutter) / ncols
                    if col_w <= 120 and ncols < 4:
                        continue
                    split = self._split_into_columns(items, col_w, max_rows_allowed)
                    if split is not None and len(split) <= ncols:
                        rows_used = max((self._rows_needed(col, col_w) for col in split), default=1)
                        needed_h = self.card_top_pad + self.card_head_h + rows_used*self.ch_lh + self.card_bot_pad
                        return dict(font=f, lh=lh, ncols=ncols, columns=split, col_w=col_w, needed_h=needed_h)
            # Fallback
            f, lh = font_ladder[-1]
            self.chip_font, self.ch_lh = f, lh
            ncols = 4
            total_w = inner_w - 34
            col_w = (total_w - (ncols-1)*self.col_gutter) / ncols
            max_rows_allowed = max(1, int(avail_h // self.ch_lh))
            split = self._split_into_columns(items, col_w, max_rows_allowed) or [[] for _ in range(ncols)]
            rows_used = max((self._rows_needed(col, col_w) for col in split), default=1)
            needed_h = self.card_top_pad + self.card_head_h + rows_used*self.ch_lh + self.card_bot_pad
            return dict(font=f, lh=lh, ncols=ncols, columns=split, col_w=col_w, needed_h=needed_h)

        def _draw_chips(self, c, items, x0, y0, max_w):
            if not items: return y0
            cur_x, cur_y = x0, y0
            c.setFont(self.font, self.chip_font)
            for txt in items:
                w = self._pill_w(txt)
                if (cur_x - x0) + w > max_w:
                    cur_x = x0
                    cur_y -= self.ch_lh
                check_center_x = cur_x + self.box_w/2 if not self.chip_style else cur_x + self.pad_x + self.box_w/2
                if self.chip_style:
                    c.setFillColor(colors.HexColor("#0f1b28"))
                    c.setStrokeColor(colors.HexColor("#2b3e50"))
                    c.setLineWidth(0.9)
                    c.roundRect(cur_x, cur_y-10, w, 20+2*self.pad_y, 12, stroke=1, fill=1)
                    text_x = cur_x+self.pad_x+(self.box_w+self.gap_box)
                else:
                    text_x = cur_x
                    if self.show_checks:
                        text_x += self.box_w + self.gap_box
                    else:
                        bullet = "• "
                        c.setFillColor(colors.HexColor("#D9E6F2"))
                        c.drawString(cur_x, cur_y+2.6, bullet)
                        text_x += stringWidth(bullet, self.font, self.chip_font)

                if self.show_checks and self.box_w:
                    c.setStrokeColor(colors.HexColor("#6a7f92"))
                    c.circle(check_center_x, cur_y + self.box_w/2, self.box_w/2, stroke=1, fill=0)
                c.setFillColor(colors.HexColor("#D9E6F2"))
                c.drawString(text_x, cur_y+2.6, txt)
                cur_x += w + self.gap
            return cur_y

        def draw(self):
            c = self.canv; c.saveState()
            c.setFillColor(colors.HexColor("#0f1620")); c.setStrokeColor(colors.HexColor("#1b2733")); c.setLineWidth(1.1)
            c.roundRect(0, 0, self.width, self.height, 28, stroke=1, fill=1)

            left_pad, right_pad = self.pad, self.pad

            # Header
            c.setFont(self.font_b, 28); c.setFillColor(colors.HexColor("#EAF2F8"))
            name = _to_clean_str(self.plan.get("athlete_name","")) or "Athlete"
            c.drawString(left_pad, self.height - self.header_h + 72, name)

            c.setFont(self.font, 13); c.setFillColor(colors.HexColor("#AFC3D4"))
            sub = f"{_to_clean_str(self.plan.get('sport','')) or 'Sport'} • Plan ID: {self.plan.get('plan_id','')}"
            c.drawString(left_pad, self.height - self.header_h + 46, sub)

            # Profile card
            card_w, card_h = 360, 114
            x = self.width - right_pad - card_w; y = self.height - self.header_h + 18
            c.setFillColor(colors.HexColor("#0e1620")); c.setStrokeColor(colors.HexColor("#21313a"))
            c.roundRect(x, y, card_w, card_h, 16, stroke=1, fill=1)
            c.setFont(self.font_b, 13); c.setFillColor(colors.HexColor("#D7E7F4"))
            c.drawString(x+16, y+card_h-24, "Profile")
            c.setFont(self.font, 11.6); c.setFillColor(colors.HexColor("#BFD1DF"))
            rows = [("Height", f"{self.plan.get('height_in', '')} in"),
                    ("Weight", f"{self.plan.get('weight_lb', '')} lb"),
                    ("Body Fat", f"{self.plan.get('body_fat_pct','')}%"),
                    ("SMM", f"{self.plan.get('skeletal_muscle_lb','')} lb")]
            yy = y+card_h-44
            for label, val in rows:
                c.drawString(x+16, yy, f"{label}: {val}"); yy -= 19

            # Divider
            c.setStrokeColor(colors.HexColor("#243646")); c.setLineWidth(1)
            c.line(left_pad, self.height - self.header_h, self.width - right_pad, self.height - self.header_h)

            # Timeline rail
            rail_top = self.height - self.header_h - self.timeline_gap
            rail_h = 0.92*inch
            usable_w = self.width - left_pad - right_pad
            rail_y = rail_top - rail_h

            c.setFillColor(colors.HexColor("#0e1620")); c.setStrokeColor(colors.HexColor("#21313a"))
            c.roundRect(left_pad, rail_y, usable_w, rail_h, 20, stroke=1, fill=1)

            # Dates
            min_d = min(p["start_date"] for p in self.phases)
            max_d = max(p["end_date"] for p in self.phases)
            total_days = max(1, (max_d - min_d).days + 1)

            first_monday = min_d - timedelta(days=min_d.weekday())
            c.setFont(self.font, 11.2); c.setFillColor(colors.HexColor("#AFC3D4")); c.setStrokeColor(colors.HexColor("#2a3a44"))
            prev_month = None; t = first_monday
            while t <= max_d + timedelta(days=7):
                x_tick = left_pad + ((t - min_d).days / total_days) * usable_w
                if (x_tick - left_pad) >= 26 and (left_pad + usable_w - x_tick) >= 26:
                    c.setLineWidth(0.8); c.line(x_tick, rail_y + rail_h, x_tick, rail_y + rail_h + 8.5)
                    c.drawCentredString(x_tick, rail_y + rail_h + 21, t.strftime("%b %d"))
                    if t.month != prev_month:
                        c.setFont(self.font_b, 12.2); c.setFillColor(colors.HexColor("#D7E7F4"))
                        c.drawString(min(self.width-70, x_tick+8), rail_y + rail_h + 40, t.strftime("%b"))
                        c.setFont(self.font, 11.2); c.setFillColor(colors.HexColor("#AFC3D4")); prev_month = t.month
                t += timedelta(days=7)

            # Phase bars
            cols = ["#19e0c1","#19b7e0","#e0a019","#e04a19","#7ae019","#b719e0"]
            bar_h = 42
            centers = []
            phase_count = max(1, len(self.phases))
            min_seg_target = usable_w / phase_count * 0.9
            min_seg_w = max(140, min(260, min_seg_target))
            for i, p in enumerate(self.phases):
                x0 = left_pad + ((p["start_date"] - min_d).days / total_days) * usable_w
                seg_w = ((p["end_date"] - p["start_date"]).days + 1) / total_days * usable_w
                x0 = max(left_pad + 22, min(x0, left_pad + usable_w - 22))
                seg_w = max(min_seg_w, min(seg_w, left_pad + usable_w - 22 - x0))
                c.setFillColor(colors.HexColor(cols[i % len(cols)]))
                c.roundRect(x0, rail_y + (rail_h-bar_h)/2, seg_w, bar_h, 15, stroke=0, fill=1)
                c.setFillColor(colors.white); c.setFont(self.font_b, 13.8)
                c.drawCentredString(x0 + seg_w/2, rail_y + rail_h/2 + 6.5, f"P{p['phase']} • {p['weeks']}w")
                focus_bar = _to_clean_str(p.get("instructions","")) or "—"
                c.setFont(self.font, 10.8)
                txt = focus_bar
                while stringWidth(txt, self.font, 10.8) > (seg_w-56) and len(txt) > 3: txt = txt[:-1]
                if txt != focus_bar and len(txt) > 1: txt = txt[:-1] + "…"
                c.drawCentredString(x0 + seg_w/2, rail_y + rail_h/2 - 9, txt)
                centers.append(x0 + seg_w/2)

            # Card boundaries
            phase_center_pairs = [(self.phases[i]["phase"], centers[i]) for i in range(len(self.phases))]
            phase_center_pairs.sort(key=lambda t: t[1])
            boundaries = [left_pad + 26]
            for i in range(1, len(phase_center_pairs)):
                boundaries.append((phase_center_pairs[i-1][1] + phase_center_pairs[i][1]) / 2.0)
            boundaries.append(left_pad + usable_w - 26)
            slots = {phase_center_pairs[i][0]: (boundaries[i], boundaries[i+1]) for i in range(len(phase_center_pairs))}

            # Available vertical real estate for cards
            top_y = rail_y - self.cards_gap
            max_card_h = top_y - self.pad

            # Chip text per phase
            phase_chip_texts = []
            for p in self.phases:
                chips = []
                for s in p.get("supplements", []):
                    nm = _to_clean_str(s.get("name",""))
                    dose = _to_clean_str(s.get("dose",""))
                    timing = _to_clean_str(s.get("timing",""))
                    bit = nm
                    if self.show_doses and dose: bit += f" — {dose}"
                    if timing and timing.lower() != "anytime": bit += f" ({timing})"
                    chips.append(bit)
                phase_chip_texts.append(chips)

            # Layout per phase (multi-column, no spillover)
            layouts = []
            computed_heights, inner_ws = [], []
            for p, chips in zip(self.phases, phase_chip_texts):
                x_left, x_right = slots[p["phase"]]
                slot_w = max(40, x_right - x_left)
                inner_w = max(slot_w - 24, 220)
                inner_w = min(inner_w, slot_w - 8)
                if inner_w < 180:
                    inner_w = max(slot_w - 12, 160)
                inner_ws.append(inner_w)

                avail_h = max_card_h - (self.card_top_pad + self.card_head_h + self.card_bot_pad)
                layout = self._best_layout_for(chips, inner_w, avail_h)
                layouts.append(layout)
                computed_heights.append(min(layout["needed_h"], max_card_h))

            # Balanced height
            card_h = min(max(computed_heights or [230]), max_card_h)

            # Draw cards & chips
            for idx_p, p in enumerate(self.phases):
                x_left, x_right = slots[p["phase"]]
                inner_w = inner_ws[idx_p]
                layout = layouts[idx_p]

                self.chip_font = layout["font"]; self.ch_lh = layout["lh"]

                cx = (x_left + x_right) / 2.0
                x = cx - inner_w/2
                y = top_y - card_h

                c.setFillColor(colors.HexColor("#0e141b")); c.setStrokeColor(colors.HexColor("#223142"))
                c.roundRect(x, y, inner_w, card_h, self.card_radius, stroke=1, fill=1)

                c.setFillColor(colors.HexColor("#EAF2F8")); c.setFont(self.font_b, 14.8)
                c.drawString(x+18, y+card_h-26, f"P{p['phase']} • {p['weeks']}w")

                c.setFont(self.font, 11.6); c.setFillColor(colors.HexColor("#AFC3D4"))
                date_str = f"{p['start_date'].strftime('%b %d')} – {p['end_date'].strftime('%b %d')}"
                c.drawString(x+18, y+card_h-46, date_str)

                c.setFillColor(colors.HexColor("#D1E2EF"))
                c.drawString(x+18, y+card_h-64, _to_clean_str(p.get("instructions","")) or " ")

                c.setStrokeColor(colors.HexColor("#243646")); c.setLineWidth(0.9)
                c.line(x+16, y+card_h-76, x+inner_w-16, y+card_h-76)

                start_y = y+card_h-100
                col_w = layout["col_w"]
                x_col = x+17
                for col_items in layout["columns"]:
                    self._draw_chips(c, col_items, x_col, start_y, col_w)
                    x_col += col_w + 14

            # Footer meta
            c.setStrokeColor(colors.HexColor("#1b2733"))
            c.setFillColor(colors.HexColor("#0e141b"))
            c.roundRect(0, 0, self.width, 28, 0, stroke=0, fill=1)
            c.setFont(self.font, 9.6); c.setFillColor(colors.HexColor("#9FB1C4"))
            gen = datetime.now().strftime("%b %d, %Y • %I:%M %p")
            c.drawString(self.pad, 10, f"Generated {gen}")
            c.drawRightString(self.width-self.pad, 10, "Nutrition Lab • Agency One-Pager")
            c.restoreState()

    # ---------- Build + Download PDF (custom 17x11 in landscape)
    st.markdown("### Generate PDF")
    if st.button("Build modern one-pager"):
        page = (17*inch, 11*inch)  # width, height
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf, pagesize=page,
            leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36
        )
        flow = [PlanOnePager(
            plan_payload, phases,
            width=page[0]-72, height=page[1]-72,
            chip_style=st.session_state.get("chip_style_cached", True),
            show_doses=st.session_state.get("show_doses_cached", True),
            show_checks=st.session_state.get("show_checks_cached", True)
        ), Spacer(0,0.25*inch)]
        doc.build(flow)
        pdf_bytes = buf.getvalue()
        st.download_button("Download PDF", data=pdf_bytes,
                           file_name=f"{plan_payload.get('athlete_name','Plan')}_Nutrition_Plan.pdf",
                           mime="application/pdf")
else:
    st.info("To enable PDF generation, install ReportLab:\n\n`pip install reportlab`")
