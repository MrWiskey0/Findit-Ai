import hashlib
import hmac
import sqlite3
from datetime import date, datetime

import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

st.set_page_config(page_title="FindIt AI | Campus Lost & Found", page_icon="🔎", layout="wide")
DB_NAME = "findit.db"
ADMIN_ITERATIONS = 200_000

# -------------------- DATABASE --------------------
def get_connection():
    return sqlite3.connect(DB_NAME, check_same_thread=False)


def create_table():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_type TEXT NOT NULL,
                item_name TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                location TEXT NOT NULL,
                date_lost_found TEXT NOT NULL,
                contact TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()


def add_report(report_type, item_name, category, description, location, date_lost_found, contact):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO reports
            (report_type, item_name, category, description, location, date_lost_found, contact, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (report_type, item_name, category, description, location, str(date_lost_found), contact,
              datetime.now().isoformat(timespec="minutes")))
        conn.commit()


def get_reports(report_type=None):
    columns = ["id", "report_type", "item_name", "category", "description", "location",
               "date_lost_found", "contact", "created_at"]
    query = "SELECT id, report_type, item_name, category, description, location, date_lost_found, contact, created_at FROM reports"
    with get_connection() as conn:
        if report_type:
            rows = conn.execute(query + " WHERE report_type=? ORDER BY id DESC", (report_type,)).fetchall()
        else:
            rows = conn.execute(query + " ORDER BY id DESC").fetchall()
    return [dict(zip(columns, row)) for row in rows]


def update_report(report_id, report_type, item_name, category, description, location, date_lost_found, contact):
    with get_connection() as conn:
        conn.execute("""
            UPDATE reports SET report_type=?, item_name=?, category=?, description=?,
            location=?, date_lost_found=?, contact=? WHERE id=?
        """, (report_type, item_name, category, description, location, str(date_lost_found), contact, report_id))
        conn.commit()


def delete_report(report_id):
    with get_connection() as conn:
        conn.execute("DELETE FROM reports WHERE id=?", (report_id,))
        conn.commit()


create_table()

# -------------------- ADMIN AUTHENTICATION --------------------
def admin_configured():
    try:
        config = st.secrets["admin"]
        return all(key in config for key in ("username", "password_hash", "password_salt"))
    except (KeyError, FileNotFoundError, TypeError):
        return False


def verify_admin_password(password):
    try:
        config = st.secrets["admin"]
        expected = str(config["password_hash"]).lower()
        salt = str(config["password_salt"])
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), ADMIN_ITERATIONS).hex()
        return hmac.compare_digest(actual, expected)
    except (KeyError, FileNotFoundError, TypeError):
        return False


# -------------------- AI MATCHING --------------------
def find_matches(report, candidates):
    if not candidates:
        return []

    def make_text(item):
        return " ".join([item["item_name"], item["category"], item["description"], item["location"]]).lower()

    documents = [make_text(report)] + [make_text(item) for item in candidates]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform(documents)
    except ValueError:
        return []
    scores = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
    results = list(zip(candidates, [float(score) for score in scores]))
    results.sort(key=lambda pair: pair[1], reverse=True)
    return results


# -------------------- THEME-AWARE DESIGN --------------------
st.markdown("""
<style>
:root { color-scheme: light dark; }
.block-container { padding-top: 1.7rem; padding-bottom: 3rem; max-width: 1200px; }
[data-testid="stAppViewContainer"] { background: var(--background-color); color: var(--text-color); }
[data-testid="stSidebar"] { background: var(--secondary-background-color); border-right: 1px solid rgba(128,128,128,.18); }
.hero { padding: 1.7rem 1.9rem; border-radius: 20px; background: linear-gradient(120deg,#142b4a,#2764a5); color:#fff; margin-bottom:1.35rem; border:1px solid rgba(255,255,255,.12); }
.hero h1,.hero p { color:#fff !important; margin-bottom:.35rem; }
.hero p { opacity:.9; font-size:1.02rem; }
.eyebrow { color:#dbeafe; font-size:.76rem; font-weight:700; letter-spacing:.12em; text-transform:uppercase; margin-bottom:.55rem; }
.section-intro { color:var(--text-color); opacity:.72; margin-top:-.45rem; margin-bottom:1rem; }
div[data-testid="stMetric"] { background:var(--secondary-background-color); border:1px solid rgba(128,128,128,.22); padding:1rem 1.05rem; border-radius:15px; }
div[data-testid="stMetricLabel"] { opacity:.78; }
div[data-testid="stForm"] { border:1px solid rgba(128,128,128,.22); border-radius:16px; padding:1.1rem; background:var(--secondary-background-color); }
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius:15px; }
.stButton>button,.stFormSubmitButton>button { border-radius:10px; font-weight:600; min-height:2.55rem; }
[data-testid="stDataFrame"] { border:1px solid rgba(128,128,128,.2); border-radius:12px; overflow:hidden; }
</style>
""", unsafe_allow_html=True)


def page_header(kicker, title, subtitle):
    st.markdown(f'<div class="hero"><div class="eyebrow">{kicker}</div><h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def show_report_card(report):
    with st.container(border=True):
        a, b = st.columns([4, 1])
        with a:
            st.markdown(f"**{report['item_name']}** · Report #{report['id']}")
            st.caption(f"{report['report_type']} · {report['category']} · {report['location']}")
        with b:
            st.markdown("🔴 **LOST**" if report["report_type"] == "Lost" else "🟢 **FOUND**")
        st.write(report["description"])
        st.caption(f"Date: {report['date_lost_found']}")


# -------------------- NAVIGATION --------------------
all_reports = get_reports()
lost_reports = [r for r in all_reports if r["report_type"] == "Lost"]
found_reports = [r for r in all_reports if r["report_type"] == "Found"]
with st.sidebar:
    st.markdown("## 🔎 FindIt AI")
    st.caption("Campus lost & found")
    page = st.radio("NAVIGATION", ["Home", "Report an item", "AI match finder", "Browse reports", "Admin dashboard", "About project"])
    st.divider()
    st.caption("First-semester engineering mini project")
    st.info("Classroom prototype: use sample data and demo contact details. Avoid publishing personal information.")

# -------------------- HOME --------------------
if page == "Home":
    page_header("CAMPUS LOST & FOUND", "Find what matters.", "A smarter campus lost-and-found desk, powered by text matching.")
    st.subheader("At a glance")
    c1, c2, c3 = st.columns(3)
    c1.metric("Total reports", len(all_reports))
    c2.metric("Lost items", len(lost_reports))
    c3.metric("Found items", len(found_reports))
    st.markdown("### Welcome to FindIt AI")
    st.markdown('<p class="section-intro">Report an item, browse campus listings, or check AI-suggested matches.</p>', unsafe_allow_html=True)
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.markdown("### 🧳 Lost something?")
            st.write("Share the item details and where you last remember seeing it.")
            if st.button("Create a lost report", use_container_width=True):
                st.session_state["quick_report_type"] = "Lost"
                st.session_state["nav_hint"] = "Report an item"
                st.rerun()
    with right:
        with st.container(border=True):
            st.markdown("### 🎁 Found something?")
            st.write("Register an item you found so its owner can look for it.")
            if st.button("Create a found report", use_container_width=True):
                st.session_state["quick_report_type"] = "Found"
                st.session_state["nav_hint"] = "Report an item"
                st.rerun()
    st.markdown("### How it works")
    steps = st.columns(4)
    for col, number, heading, detail in zip(steps, ["01", "02", "03", "04"], ["Submit", "Store", "Compare", "Verify"],
            ["Add a lost or found report.", "The report is saved in the database.", "AI ranks possible opposite-type matches.", "Verify ownership before returning an item."]):
        with col:
            with st.container(border=True):
                st.caption(number)
                st.markdown(f"**{heading}**")
                st.caption(detail)
    st.caption("AI suggestions are based on text similarity. They are not proof of identity or ownership.")

# -------------------- REPORT SUBMISSION --------------------
elif page == "Report an item":
    page_header("NEW LISTING", "Report an item", "Add clear details to help the right person recognise the item.")
    default_type = st.session_state.pop("quick_report_type", "Lost")
    categories = ["Electronics", "Books & stationery", "Bags", "Clothing", "ID cards", "Accessories", "Keys", "Bottles", "Other"]
    with st.form("report_form", clear_on_submit=True):
        report_type = st.radio("Report type", ["Lost", "Found"], horizontal=True, index=0 if default_type == "Lost" else 1)
        item_name = st.text_input("Item name", placeholder="e.g. Black water bottle")
        category = st.selectbox("Category", categories)
        description = st.text_area("Description", placeholder="Mention colour, brand, size, or distinctive features.", height=110)
        location = st.text_input("Campus location", placeholder="e.g. Central library")
        date_lost_found = st.date_input("Date lost / found", value=date.today())
        contact = st.text_input("Contact method", placeholder="Use a demo email or supervised campus contact")
        submitted = st.form_submit_button("Submit report", type="primary", use_container_width=True)
        if submitted:
            if not all([item_name.strip(), description.strip(), location.strip(), contact.strip()]):
                st.error("Please complete all text fields.")
            else:
                add_report(report_type, item_name.strip(), category, description.strip(), location.strip(), date_lost_found, contact.strip())
                st.success("Your report has been saved.")
                st.info("Open AI match finder to check for possible matches.")

# -------------------- AI MATCH FINDER --------------------
elif page == "AI match finder":
    page_header("SMART SEARCH", "AI match finder", "Compare a report with listings of the opposite type.")
    if not all_reports:
        st.info("There are no reports yet. Add sample lost and found reports first.")
    else:
        choices = {f"#{r['id']} · {r['report_type']} · {r['item_name']}": r for r in all_reports}
        selected_label = st.selectbox("Choose a report to find a match for", list(choices.keys()))
        selected = choices[selected_label]
        opposite_type = "Found" if selected["report_type"] == "Lost" else "Lost"
        candidates = [r for r in all_reports if r["report_type"] == opposite_type]
        with st.container(border=True):
            st.markdown(f"**Selected:** {selected['item_name']}")
            st.caption(f"{selected['report_type']} · {selected['category']} · {selected['location']}")
            st.write(selected["description"])
        if st.button("Find possible matches", type="primary"):
            results = find_matches(selected, candidates)
            if not results:
                st.warning("No comparison could be made yet. Add reports with useful descriptions.")
            else:
                st.write(f"Comparing against {len(candidates)} {opposite_type.lower()} report(s).")
                shown = 0
                for item, score in results:
                    if score <= 0:
                        continue
                    shown += 1
                    with st.container(border=True):
                        st.markdown(f"**{item['item_name']}** · Report #{item['id']}")
                        st.caption(f"{item['category']} · {item['location']}")
                        st.write(item["description"])
                        st.progress(min(score, 1.0), text=f"Text similarity: {round(score * 100, 1)}%")
                if shown == 0:
                    st.warning("No text overlap was found. Try a more detailed description.")
                st.caption("Similarity is a ranking signal, not a probability. Always verify the item with its owner.")

# -------------------- BROWSE REPORTS --------------------
elif page == "Browse reports":
    page_header("CAMPUS LISTINGS", "Browse reports", "Explore reported lost and found items.")
    filter_type = st.selectbox("Show reports", ["All", "Lost", "Found"])
    search_text = st.text_input("Search listings", placeholder="Search item, category, description or location").strip().lower()
    filtered = [r for r in all_reports if (filter_type == "All" or r["report_type"] == filter_type) and
                (not search_text or search_text in " ".join([r["item_name"], r["category"], r["description"], r["location"], str(r["id"])]).lower())]
    st.caption(f"{len(filtered)} report(s) found")
    if not filtered:
        st.info("No reports match your search.")
    else:
        for report in filtered:
            show_report_card(report)

# -------------------- ADMIN DASHBOARD --------------------
elif page == "Admin dashboard":
    page_header("RESTRICTED AREA", "Admin dashboard", "Manage campus reports and review activity.")
    if not admin_configured():
        st.error("Admin login is not configured yet.")
        st.markdown("""
        **Set up your admin credentials before using this page.**

        1. Create a `.streamlit` folder in your project folder.
        2. Create `secrets.toml` inside it.
        3. Add the username, password salt and generated password hash using the setup instructions provided with this update.
        4. Restart the app.

        Keep `secrets.toml` private. Never upload it to GitHub.
        """)
        st.code('[admin]\nusername = "your-admin-username"\npassword_salt = "your-random-salt"\npassword_hash = "your-generated-password-hash"', language="toml")
    elif not st.session_state.get("is_admin", False):
        st.markdown("### Admin sign in")
        st.write("Sign in to access report management tools.")
        with st.form("admin_login_form"):
            username = st.text_input("Admin username")
            password = st.text_input("Admin password", type="password")
            login_clicked = st.form_submit_button("Sign in", type="primary", use_container_width=True)
        if login_clicked:
            configured_username = str(st.secrets["admin"]["username"])
            if hmac.compare_digest(username, configured_username) and verify_admin_password(password):
                st.session_state["is_admin"] = True
                st.session_state.pop("admin_login_error", None)
                st.rerun()
            else:
                st.session_state["admin_login_error"] = "The username or password is incorrect."
        if st.session_state.get("admin_login_error"):
            st.error(st.session_state["admin_login_error"])
        st.caption("Admin access is separate from the public report-submission pages.")
    else:
        col1, col2 = st.columns([4, 1])
        with col1:
            st.success("Signed in as administrator.")
        with col2:
            if st.button("Log out", use_container_width=True):
                st.session_state["is_admin"] = False
                st.rerun()

        admin_reports = get_reports()
        admin_lost = [r for r in admin_reports if r["report_type"] == "Lost"]
        admin_found = [r for r in admin_reports if r["report_type"] == "Found"]
        st.markdown("### Overview")
        metrics = st.columns(4)
        metrics[0].metric("All reports", len(admin_reports))
        metrics[1].metric("Lost", len(admin_lost))
        metrics[2].metric("Found", len(admin_found))
        metrics[3].metric("Categories", len(set(r["category"] for r in admin_reports)))
        if admin_reports:
            st.markdown("### Reports by category")
            category_counts = {}
            for report in admin_reports:
                category_counts[report["category"]] = category_counts.get(report["category"], 0) + 1
            st.bar_chart(category_counts)

        st.divider()
        st.markdown("### Search and manage reports")
        search_admin = st.text_input("Search all report fields", placeholder="Enter report ID, item, category, type or location", key="admin_search").strip().lower()
        type_filter = st.selectbox("Report type", ["All", "Lost", "Found"], key="admin_type_filter")
        matching = [r for r in admin_reports if (type_filter == "All" or r["report_type"] == type_filter) and
                    (not search_admin or search_admin in " ".join([str(r["id"]), r["report_type"], r["item_name"], r["category"], r["description"], r["location"], r["date_lost_found"], r["contact"]]).lower())]
        st.caption(f"{len(matching)} matching report(s)")
        if matching:
            st.dataframe([{"ID": r["id"], "Type": r["report_type"], "Item": r["item_name"], "Category": r["category"], "Location": r["location"], "Date": r["date_lost_found"]} for r in matching], use_container_width=True, hide_index=True)
            options = {f"#{r['id']} · {r['report_type']} · {r['item_name']}": r for r in matching}
            chosen = st.selectbox("Choose a report to edit or delete", list(options.keys()))
            record = options[chosen]
            record_id = record["id"]
            edit_tab, delete_tab = st.tabs(["✏️ Edit report", "🗑️ Delete report"])
            with edit_tab:
                st.caption(f"Editing report #{record_id}")
                categories = ["Electronics", "Books & stationery", "Bags", "Clothing", "ID cards", "Accessories", "Keys", "Bottles", "Other"]
                if record["category"] not in categories:
                    categories.append(record["category"])
                try:
                    existing_date = date.fromisoformat(record["date_lost_found"])
                except (TypeError, ValueError):
                    existing_date = date.today()
                with st.form(f"edit_report_{record_id}"):
                    new_type = st.selectbox("Report type", ["Lost", "Found"], index=0 if record["report_type"] == "Lost" else 1)
                    new_name = st.text_input("Item name", value=record["item_name"])
                    new_category = st.selectbox("Category", categories, index=categories.index(record["category"]))
                    new_description = st.text_area("Description", value=record["description"], height=110)
                    new_location = st.text_input("Location", value=record["location"])
                    new_date = st.date_input("Date lost / found", value=existing_date)
                    new_contact = st.text_input("Contact method", value=record["contact"])
                    save = st.form_submit_button("Save changes", type="primary", use_container_width=True)
                    if save:
                        if not all([new_name.strip(), new_description.strip(), new_location.strip(), new_contact.strip()]):
                            st.error("Please complete all fields before saving.")
                        else:
                            update_report(record_id, new_type, new_name.strip(), new_category, new_description.strip(), new_location.strip(), new_date, new_contact.strip())
                            st.success(f"Report #{record_id} updated.")
                            st.rerun()
            with delete_tab:
                st.warning(f"You are about to permanently delete report #{record_id}: {record['item_name']}.")
                confirm = st.checkbox("I understand this deletion cannot be undone.", key=f"confirm_delete_{record_id}")
                if st.button("Permanently delete report", type="primary", disabled=not confirm, key=f"delete_button_{record_id}"):
                    delete_report(record_id)
                    st.success(f"Report #{record_id} deleted.")
                    st.rerun()
        else:
            st.info("No reports match the current filters.")

# -------------------- ABOUT --------------------
elif page == "About project":
    page_header("ABOUT THE PROJECT", "A simple idea, made smarter.", "An academic prototype for campus lost-and-found management.")
    st.markdown("### What FindIt AI does")
    st.write("FindIt AI stores lost and found reports and uses TF-IDF text vectorization with cosine similarity to rank possible matches between opposite report types.")
    st.markdown("### AI workflow")
    st.code("Text descriptions  →  TF-IDF vectors  →  Cosine similarity  →  Ranked suggestions")
    st.markdown("### Current limitations")
    st.write("- Matching depends on the words users enter.\n- A high similarity score does not prove ownership.\n- This prototype does not authenticate student identities.\n- Public report submission and browsing remain available without an account.\n- Use dummy contact information in public demonstrations.")
    st.markdown("### Future enhancements")
    st.write("- College login and verified student accounts.\n- Persistent hosted database for cloud deployment.\n- Email notifications for likely matches.\n- Report expiry and item-return status.")
