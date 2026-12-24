import calendar
from datetime import date
import json
from pathlib import Path
from typing import Any
import pandas as pd
import plotly.express as px
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "expenses.json"
CONFIG_FILE = BASE_DIR / ".streamlit" / "config.toml"

CATEGORIES = [
    "Mess/Food",
    "Snacks/Outing",
    "Travel",
    "Recharge/Bills",
    "Study/Print",
    "Misc",
]

CATEGORY_COLORS = {
    "Mess/Food": "#38bdf8",
    "Snacks/Outing": "#fb7185",
    "Travel": "#facc15",
    "Recharge/Bills": "#a78bfa",
    "Study/Print": "#34d399",
    "Misc": "#fb923c",
}

DEFAULT_DATA: dict[str, Any] = {
    "monthly_budget": 0.0,
    "expenses": [],
}


def ensure_dark_theme_config() -> None:
    """Create .streamlit/config.toml automatically so popups & calendars stay dark."""
    if CONFIG_FILE.exists():
        return
    try:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(
            '[theme]\nbase = "dark"\nbackgroundColor = "#0b0d17"\nsecondaryBackgroundColor = "#162033"\ntextColor = "#f8fafc"\n',
            encoding="utf-8",
        )
    except OSError:
        pass


# ---------------- STORAGE LOGIC ----------------
def load_data(filepath: str | Path) -> dict[str, Any]:
    """Load budget and expenses from a JSON file safely."""
    path = Path(filepath)
    if not path.exists():
        return {"monthly_budget": DEFAULT_DATA["monthly_budget"], "expenses": []}

    try:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return {"monthly_budget": DEFAULT_DATA["monthly_budget"], "expenses": []}

        data = json.loads(content)
        if not isinstance(data, dict):
            return {"monthly_budget": DEFAULT_DATA["monthly_budget"], "expenses": []}

        budget = float(data.get("monthly_budget", 0.0))
        expenses = data.get("expenses", [])
        if not isinstance(expenses, list):
            expenses = []

        return {
            "monthly_budget": max(0.0, budget),
            "expenses": expenses,
        }
    except (json.JSONDecodeError, ValueError, TypeError):
        return {"monthly_budget": DEFAULT_DATA["monthly_budget"], "expenses": []}


def save_data(filepath: str | Path, data: dict[str, Any]) -> None:
    """Save budget and expenses to a JSON file."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def reset_data(filepath: str | Path) -> dict[str, Any]:
    """Reset budget and expenses to default state for a fresh month."""
    fresh = {"monthly_budget": 0.0, "expenses": []}
    save_data(filepath, fresh)
    return fresh


# ---------------- TRACKER LOGIC ----------------
def set_monthly_budget(data: dict[str, Any], budget: float) -> dict[str, Any]:
    """Update the monthly pocket-money budget."""
    if budget <= 0:
        raise ValueError("Budget must be greater than 0.")
    data["monthly_budget"] = float(budget)
    return data


def add_expense(
    data: dict[str, Any],
    amount: float,
    category: str,
    note: str = "",
    expense_date: str | None = None,
) -> dict[str, Any]:
    """Validate and append a new expense entry."""
    if amount <= 0:
        raise ValueError("Expense amount must be greater than 0.")
    if category not in CATEGORIES:
        raise ValueError(f"Invalid category: {category}")

    expenses = data.setdefault("expenses", [])
    next_id = max([int(item.get("id", 0)) for item in expenses], default=0) + 1
    clean_date = expense_date.strip() if expense_date else date.today().isoformat()

    entry = {
        "id": next_id,
        "date": clean_date,
        "amount": round(float(amount), 2),
        "category": category,
        "note": note.strip(),
    }
    expenses.append(entry)
    return data


def delete_expense(data: dict[str, Any], expense_id: int) -> dict[str, Any]:
    """Remove an expense by ID."""
    expenses = data.get("expenses", [])
    data["expenses"] = [item for item in expenses if int(item.get("id", -1)) != expense_id]
    return data


def get_total_spent(data: dict[str, Any]) -> float:
    """Calculate total amount spent so far."""
    expenses = data.get("expenses", [])
    return round(sum(float(item.get("amount", 0.0)) for item in expenses), 2)


def get_today_spent(data: dict[str, Any], target_date: date | None = None) -> float:
    """Calculate total amount spent on a specific date (defaults to today)."""
    day_str = (target_date or date.today()).isoformat()
    expenses = data.get("expenses", [])
    return round(
        sum(float(item.get("amount", 0.0)) for item in expenses if item.get("date") == day_str),
        2,
    )


def get_remaining_budget(data: dict[str, Any]) -> float:
    """Calculate remaining budget (can be negative if overspent)."""
    budget = float(data.get("monthly_budget", 0.0))
    spent = get_total_spent(data)
    return round(budget - spent, 2)


def get_category_totals(data: dict[str, Any]) -> dict[str, float]:
    """Return total spent per category."""
    totals = {cat: 0.0 for cat in CATEGORIES}
    for item in data.get("expenses", []):
        cat = item.get("category", "Misc")
        amt = float(item.get("amount", 0.0))
        totals[cat] = round(totals.get(cat, 0.0) + amt, 2)
    return totals


def get_remaining_days_in_month(today: date) -> int:
    """Calculate remaining days in the current month including today."""
    total_days = calendar.monthrange(today.year, today.month)[1]
    return max(1, total_days - today.day + 1)


def get_safe_daily_limit(data: dict[str, Any], days_left: int) -> dict[str, Any]:
    """Calculate how much can be spent safely per day for remaining days."""
    if days_left < 1:
        days_left = 1

    remaining = get_remaining_budget(data)
    budget = float(data.get("monthly_budget", 0.0))

    if budget <= 0:
        return {
            "status": "no_budget",
            "safe_per_day": 0.0,
            "message": "Set your monthly allowance on the left sidebar first to unlock your daily pulse.",
        }

    if remaining <= 0:
        return {
            "status": "over_budget",
            "safe_per_day": 0.0,
            "message": f"Over budget by ₹{abs(remaining):.2f}. Switch to mess food and pause outings.",
        }

    safe_per_day = round(remaining / days_left, 2)
    return {
        "status": "ok",
        "safe_per_day": safe_per_day,
        "message": f"Safe zone: up to ₹{safe_per_day:.2f}/day for the next {days_left} day(s).",
    }


# ---------------- ADVISOR LOGIC ----------------
def generate_spending_tips(data: dict[str, Any]) -> list[str]:
    """Generate practical tips based on budget usage and category leaks."""
    budget = float(data.get("monthly_budget", 0.0))
    spent = get_total_spent(data)
    remaining = get_remaining_budget(data)
    cat_totals = get_category_totals(data)
    tips: list[str] = []

    if budget <= 0:
        return ["Set your monthly pocket money on the left sidebar to start tracking."]

    if not data.get("expenses"):
        return ["No expenses logged yet. Add today's expenses to spot spending leaks."]

    used_pct = (spent / budget) * 100
    if remaining < 0:
        tips.append(
            f"Over budget by ₹{abs(remaining):.2f} ({used_pct:.1f}% used). "
            "Stick to mess/home food and skip extra snacks until next allowance."
        )
    elif used_pct >= 80:
        tips.append(
            f"{used_pct:.1f}% of budget used with ₹{remaining:.2f} remaining. "
            "Keep daily spend strictly essential."
        )

    snacks_spent = cat_totals.get("Snacks/Outing", 0.0)
    if snacks_spent > 0 and (snacks_spent / budget) >= 0.25:
        snacks_pct = (snacks_spent / budget) * 100
        tips.append(
            f"Snacks/Outing is eating {snacks_pct:.1f}% of your budget (₹{snacks_spent:.2f}). "
            "Capping tea/snacks/outings to 2 times a week saves big."
        )

    top_cat, top_amt = max(cat_totals.items(), key=lambda x: x[1])
    if top_amt > 0:
        tips.append(f"Top leak right now: {top_cat} (₹{top_amt:,.2f}).")

    if not tips:
        tips.append("Your spending rhythm looks clean and well within limits.")

    return tips


# ---------------- STYLING ----------------
def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        .stApp, .main, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
            background: radial-gradient(circle at top left, #171636 0%, #0b0d17 48%, #07090f 100%) !important;
            color: #f8fafc !important;
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #11162a 0%, #0b0e1c 100%) !important;
            border-right: 1px solid rgba(148, 163, 184, 0.22);
        }
        [data-testid="stSidebar"] *,
        [data-testid="stForm"] *,
        .stMarkdown, .stMarkdown p, .stMarkdown li, .stMarkdown h1, .stMarkdown h2,
        .stMarkdown h3, .stMarkdown h4, label, .stText, p, span, div {
            color: #f8fafc;
        }
        [data-testid="stForm"] {
            background-color: rgba(15, 23, 42, 0.72) !important;
            border: 1px solid rgba(148, 163, 184, 0.22) !important;
            border-radius: 14px !important;
            padding: 14px !important;
        }

        [data-testid="stSelectbox"],
        [data-testid="stSelectbox"] > div,
        [data-testid="stSelectbox"] > div > div,
        [data-testid="stDateInput"],
        [data-testid="stDateInput"] > div,
        [data-testid="stDateInput"] > div > div,
        [data-testid="stDateInput"] input,
        [data-baseweb="base-input"],
        [data-baseweb="input"],
        [data-baseweb="input"] input,
        [data-baseweb="select"],
        [data-baseweb="select"] > div,
        [data-baseweb="select"] > div > div,
        [data-baseweb="select"] [aria-selected],
        .stTextInput input,
        .stNumberInput input,
        .stNumberInput button {
            background-color: #162033 !important;
            background: #162033 !important;
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
            caret-color: #67e8f9 !important;
        }

        [data-testid="stSelectbox"] > div > div,
        [data-testid="stDateInput"] > div > div,
        [data-baseweb="select"] > div,
        [data-baseweb="input"] {
            border: 1px solid rgba(125, 211, 252, 0.42) !important;
            border-radius: 10px !important;
        }

        .stNumberInput button:hover {
            background-color: #243452 !important;
        }

        [data-baseweb="select"] span,
        [data-baseweb="select"] div,
        [data-baseweb="select"] svg,
        [data-testid="stDateInput"] span,
        [data-testid="stDateInput"] svg,
        .stNumberInput button,
        .stNumberInput svg {
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
            fill: #f8fafc !important;
        }

        [data-baseweb="popover"],
        [data-baseweb="popover"] > div,
        [data-baseweb="popover"] ul,
        [data-baseweb="popover"] li,
        [data-baseweb="menu"],
        [data-baseweb="menu"] ul,
        [data-baseweb="menu"] li,
        [role="listbox"],
        [role="listbox"] li,
        [data-baseweb="calendar"],
        [data-baseweb="calendar"] > div,
        [data-baseweb="calendar"] > div > div,
        [data-baseweb="calendar"] table,
        [data-baseweb="calendar"] thead,
        [data-baseweb="calendar"] tbody,
        [data-baseweb="calendar"] tr,
        [data-baseweb="calendar"] td,
        [data-baseweb="calendar"] th {
            background-color: #162033 !important;
            background: #162033 !important;
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
        }
        [data-baseweb="popover"] li:hover,
        [data-baseweb="menu"] li:hover,
        [role="listbox"] li:hover {
            background-color: #25385a !important;
            color: #67e8f9 !important;
            -webkit-text-fill-color: #67e8f9 !important;
        }
        [data-baseweb="calendar"] button,
        [data-baseweb="calendar"] div,
        [data-baseweb="calendar"] span {
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
        }
        [data-baseweb="calendar"] td button:hover {
            background-color: #25385a !important;
            color: #67e8f9 !important;
            -webkit-text-fill-color: #67e8f9 !important;
        }
        [data-baseweb="calendar"] [aria-selected="true"],
        [data-baseweb="calendar"] button[aria-selected="true"] {
            background-color: #06b6d4 !important;
            background: #06b6d4 !important;
            color: #07090f !important;
            -webkit-text-fill-color: #07090f !important;
            font-weight: 700 !important;
        }

        [data-testid="stAlert"],
        [data-testid="stAlert"] > div,
        [data-testid="stNotification"],
        .stAlert,
        div[role="alert"] {
            background-color: #132238 !important;
            background: #132238 !important;
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
            border: 1px solid rgba(56, 189, 248, 0.45) !important;
            border-radius: 12px !important;
        }
        [data-testid="stAlert"] *,
        [data-testid="stNotification"] *,
        .stAlert *,
        div[role="alert"] * {
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
        }

        [data-testid="stDataFrame"],
        [data-testid="stDataFrame"] > div,
        [data-testid="stDataFrame"] iframe,
        [data-testid="stTable"],
        [data-testid="stTable"] table,
        [data-testid="stTable"] th,
        [data-testid="stTable"] td {
            background-color: #111827 !important;
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
            border-color: rgba(148, 163, 184, 0.25) !important;
            border-radius: 12px !important;
        }

        [data-testid="stExpander"] summary {
            color: #fbbf24 !important;
            -webkit-text-fill-color: #fbbf24 !important;
            background-color: rgba(30, 41, 59, 0.75) !important;
            border-radius: 10px !important;
        }
        .pulse-hero {
            background: linear-gradient(125deg, rgba(124, 58, 237, 0.28), rgba(6, 182, 212, 0.2), rgba(236, 72, 153, 0.2));
            border: 1px solid rgba(255, 255, 255, 0.16);
            border-radius: 20px;
            padding: 20px 24px;
            margin-bottom: 18px;
            box-shadow: 0 18px 45px rgba(0, 0, 0, 0.45);
        }
        .pulse-badge {
            display: inline-block;
            background: rgba(34, 211, 238, 0.18);
            border: 1px solid rgba(34, 211, 238, 0.5);
            color: #67e8f9 !important;
            -webkit-text-fill-color: #67e8f9 !important;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            margin-bottom: 8px;
        }
        .pulse-title {
            font-size: 2.1rem;
            font-weight: 800;
            margin: 0;
            background: linear-gradient(90deg, #ffffff 0%, #67e8f9 48%, #f472b6 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .pulse-sub {
            color: #e2e8f0 !important;
            -webkit-text-fill-color: #e2e8f0 !important;
            margin-top: 6px;
            margin-bottom: 0;
            font-size: 0.98rem;
        }
        .kpi-card {
            background: rgba(17, 24, 39, 0.88);
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 16px;
            padding: 16px 18px;
            box-shadow: 0 10px 26px rgba(0, 0, 0, 0.35);
            transition: transform 0.15s ease, border-color 0.15s ease;
        }
        .kpi-card:hover {
            transform: translateY(-2px);
            border-color: rgba(103, 232, 249, 0.55);
        }
        .kpi-label {
            font-size: 0.8rem;
            color: #cbd5e1 !important;
            -webkit-text-fill-color: #cbd5e1 !important;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 6px;
        }
        .kpi-value {
            font-size: 1.5rem;
            font-weight: 700;
            line-height: 1.2;
        }
        .kpi-sub {
            font-size: 0.8rem;
            color: #e2e8f0 !important;
            -webkit-text-fill-color: #e2e8f0 !important;
            margin-top: 6px;
        }
        .c-cyan { color: #38bdf8 !important; -webkit-text-fill-color: #38bdf8 !important; }
        .c-rose { color: #fb7185 !important; -webkit-text-fill-color: #fb7185 !important; }
        .c-emerald { color: #34d399 !important; -webkit-text-fill-color: #34d399 !important; }
        .c-amber { color: #fbbf24 !important; -webkit-text-fill-color: #fbbf24 !important; }
        .c-violet { color: #c084fc !important; -webkit-text-fill-color: #c084fc !important; }
        .glass-panel {
            background: rgba(15, 23, 42, 0.82);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 18px;
            padding: 18px 20px;
            margin-top: 8px;
            margin-bottom: 14px;
        }
        .tip-pill {
            background: rgba(30, 41, 59, 0.9);
            border-left: 4px solid #38bdf8;
            border-radius: 10px;
            padding: 11px 14px;
            margin-bottom: 10px;
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
            font-size: 0.92rem;
        }

        .stButton > button,
        .stDownloadButton > button,
        [data-testid="stFormSubmitButton"] > button,
        [data-testid="stBaseButton-secondaryFormSubmit"] {
            background: linear-gradient(90deg, #7c3aed 0%, #06b6d4 100%) !important;
            background-color: #7c3aed !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            border: none !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
        }
        .stButton > button *,
        .stDownloadButton > button *,
        [data-testid="stFormSubmitButton"] > button *,
        [data-testid="stBaseButton-secondaryFormSubmit"] * {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
        }
        .stButton > button:hover,
        .stDownloadButton > button:hover,
        [data-testid="stFormSubmitButton"] > button:hover,
        [data-testid="stBaseButton-secondaryFormSubmit"]:hover {
            filter: brightness(1.12);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, sub: str, color_class: str) -> None:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value {color_class}">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------- STREAMLIT UI ----------------
def main() -> None:
    ensure_dark_theme_config()
    st.set_page_config(page_title="PocketPulse", page_icon="⚡", layout="wide")
    inject_custom_css()

    hero_left, hero_right = st.columns([6.5, 1.5], vertical_alignment="center")
    with hero_left:
        st.markdown(
            """
            <div class="pulse-hero">
                <div class="pulse-badge">⚡ POCKET RADAR</div>
                <h1 class="pulse-title">⚡ PocketPulse</h1>
                <p class="pulse-sub">Hostel and college allowance tracker — catch money leaks early and keep your daily burn rate sharp.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hero_right:
        if st.button("Reset Month", key="top_reset_btn", use_container_width=True):
            reset_data(DATA_FILE)
            st.toast("Reset done! Set next month's allowance on the left.")
            st.rerun()

    data = load_data(DATA_FILE)
    budget = float(data.get("monthly_budget", 0.0))
    total_spent = get_total_spent(data)
    today_spent = get_today_spent(data)
    remaining = get_remaining_budget(data)
    days_left = get_remaining_days_in_month(date.today())
    daily_info = get_safe_daily_limit(data, days_left)
    today_left = round(daily_info["safe_per_day"] - today_spent, 2) if daily_info["status"] == "ok" else 0.0

    with st.sidebar:
        st.header("1. Monthly Allowance")
        budget_input = st.number_input(
            "Monthly Budget (₹)",
            min_value=0.0,
            value=budget,
            step=500.0,
        )
        if st.button("Save Budget", use_container_width=True):
            try:
                data = set_monthly_budget(data, budget_input)
                save_data(DATA_FILE, data)
                st.success("Budget updated!")
                st.rerun()
            except ValueError as err:
                st.error(str(err))

        st.divider()
        st.header("💸 2. Log Expense")
        with st.form("add_expense_form", clear_on_submit=True):
            amount = st.number_input("Amount (₹)", min_value=0.0, step=10.0)
            category = st.selectbox("Category", CATEGORIES)
            exp_date = st.date_input("Date", value=date.today())
            note = st.text_input("Note (e.g., Tea, auto, print)")
            submitted = st.form_submit_button("Add Expense", use_container_width=True)

            if submitted:
                try:
                    data = add_expense(
                        data=data,
                        amount=amount,
                        category=category,
                        note=note,
                        expense_date=exp_date.isoformat(),
                    )
                    save_data(DATA_FILE, data)
                    st.success("Expense added!")
                    st.rerun()
                except ValueError as err:
                    st.error(str(err))

        st.divider()
        with st.expander("Danger Zone"):
            if st.button("Reset All Data", use_container_width=True):
                reset_data(DATA_FILE)
                st.warning("All PocketPulse data reset.")
                st.rerun()

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        render_kpi_card("Monthly Budget", f"₹{budget:,.2f}", "Pocket allowance", "c-cyan")
    with col2:
        render_kpi_card("Total Spent", f"₹{total_spent:,.2f}", "So far this month", "c-rose")
    with col3:
        rem_color = "c-emerald" if remaining >= 0 else "c-rose"
        render_kpi_card("Remaining", f"₹{remaining:,.2f}", "Net left in pocket", rem_color)
    with col4:
        render_kpi_card(
            "Safe Daily Limit",
            f"₹{daily_info['safe_per_day']:,.2f}",
            f"{days_left} day(s) left",
            "c-amber",
        )
    with col5:
        today_sub = f"₹{today_left:,.2f} left today" if daily_info["status"] == "ok" else "Daily cap active"
        render_kpi_card("Spent Today", f"₹{today_spent:,.2f}", today_sub, "c-violet")

    st.write("")
    if budget > 0:
        used_ratio = min(max(total_spent / budget, 0.0), 1.0)
        used_pct = (total_spent / budget) * 100
        st.progress(used_ratio, text=f"Budget Burn: {used_pct:.1f}% used")

    if daily_info["status"] == "over_budget":
        st.error(daily_info["message"])
    elif daily_info["status"] == "ok":
        st.success(daily_info["message"])
    else:
        st.info(daily_info["message"])

    left_col, right_col = st.columns([1.05, 1.15])

    with left_col:
        st.markdown('<div class="glass-panel">', unsafe_allow_html=True)
        st.subheader("Smart Pulse Tips")
        for tip in generate_spending_tips(data):
            st.markdown(f'<div class="tip-pill">{tip}</div>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    with right_col:
        st.markdown('<div class="glass-panel">', unsafe_allow_html=True)
        st.subheader("📊 Category Color Radar")
        cat_totals = get_category_totals(data)
        chart_df = pd.DataFrame(
            {"Category": list(cat_totals.keys()), "Amount (₹)": list(cat_totals.values())}
        )
        fig = px.bar(
            chart_df,
            x="Category",
            y="Amount (₹)",
            color="Category",
            color_discrete_map=CATEGORY_COLORS,
            text_auto=".0f",
        )
        fig.update_traces(textfont=dict(color="#f8fafc", size=12))
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(15,23,42,0.55)",
            font=dict(color="#f8fafc"),
            showlegend=False,
            margin=dict(l=10, r=10, t=20, b=10),
            height=300,
        )
        fig.update_xaxes(showgrid=False, tickfont=dict(color="#f8fafc"))
        fig.update_yaxes(showgrid=True, gridcolor="rgba(148,163,184,0.18)", tickfont=dict(color="#e2e8f0"))
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="glass-panel">', unsafe_allow_html=True)
    st.subheader("Expense Feed")
    expenses = data.get("expenses", [])
    if expenses:
        df = pd.DataFrame(expenses).sort_values(by="id", ascending=False)

        filter_col1, filter_col2 = st.columns([1, 2])
        with filter_col1:
            selected_cat = st.selectbox("Filter by Category", ["All"] + CATEGORIES)
        with filter_col2:
            search_text = st.text_input("Search in Note", placeholder="e.g., samosa, auto, print")

        filtered_df = df.copy()
        if selected_cat != "All":
            filtered_df = filtered_df[filtered_df["category"] == selected_cat]
        if search_text.strip():
            filtered_df = filtered_df[
                filtered_df["note"].astype(str).str.contains(search_text.strip(), case=False, na=False)
            ]

        st.dataframe(filtered_df, use_container_width=True, hide_index=True)

        csv_data = filtered_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Export Filtered CSV",
            data=csv_data,
            file_name="pocket_pulse_expenses.csv",
            mime="text/csv",
        )

        st.markdown("#### Delete an Expense")
        del_col1, del_col2 = st.columns([1, 2])
        with del_col1:
            del_id = st.number_input("Expense ID", min_value=0, step=1)
        with del_col2:
            st.write("")
            st.write("")
            if st.button("Delete Expense"):
                if del_id > 0:
                    data = delete_expense(data, int(del_id))
                    save_data(DATA_FILE, data)
                    st.success(f"Deleted expense #{int(del_id)}")
                    st.rerun()
    else:
        st.write("No expenses recorded yet.")
    st.markdown("</div>", unsafe_allow_html=True)


if __name__ == "__main__":
    main()