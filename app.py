import hashlib
import hmac
import re
import secrets
import sqlite3
from urllib.parse import quote
from datetime import date, datetime

import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

st.set_page_config(page_title="FindIt AI | Campus Lost & Found", page_icon="🔎", layout="wide", initial_sidebar_state="expanded")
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
                created_at TEXT NOT NULL,
                image BLOB,
                owner_code_hash TEXT
            )
        """)
        existing_columns = {row[1] for row in conn.execute("PRAGMA table_info(reports)").fetchall()}
        if "image" not in existing_columns:
            conn.execute("ALTER TABLE reports ADD COLUMN image BLOB")
        if "owner_code_hash" not in existing_columns:
            conn.execute("ALTER TABLE reports ADD COLUMN owner_code_hash TEXT")
        conn.commit()


def add_report(report_type, item_name, category, description, location, date_lost_found, contact, image_bytes=None):
    # A private one-time code allows the submitter to remove their listing later.
    owner_code = secrets.token_urlsafe(9)
    owner_code_hash = hashlib.sha256(owner_code.encode("utf-8")).hexdigest()
    with get_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO reports
            (report_type, item_name, category, description, location, date_lost_found, contact, created_at, image, owner_code_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (report_type, item_name, category, description, location, str(date_lost_found), contact,
              datetime.now().isoformat(timespec="minutes"), image_bytes, owner_code_hash))
        report_id = cursor.lastrowid
        conn.commit()
    return report_id, owner_code


def remove_own_report(report_id, owner_code):
    supplied_hash = hashlib.sha256(owner_code.strip().encode("utf-8")).hexdigest()
    with get_connection() as conn:
        row = conn.execute("SELECT owner_code_hash FROM reports WHERE id=?", (report_id,)).fetchone()
        if not row or not row[0] or not hmac.compare_digest(supplied_hash, row[0]):
            return False
        conn.execute("DELETE FROM reports WHERE id=?", (report_id,))
        conn.commit()
    return True


def get_reports(report_type=None):
    columns = ["id", "report_type", "item_name", "category", "description", "location",
               "date_lost_found", "contact", "created_at", "image"]
    query = "SELECT id, report_type, item_name, category, description, location, date_lost_found, contact, created_at, image FROM reports"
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
/* Theme-aware styling: Streamlit supplies these variables in light and dark mode. */
:root { color-scheme: light dark; }
.block-container { width: 100%; max-width: 1180px; padding: 1.8rem 2rem 3rem; }
[data-testid="stAppViewContainer"] { background: var(--background-color); color: var(--text-color); }
[data-testid="stSidebar"] { background: var(--secondary-background-color); border-right: 1px solid rgba(128,128,128,.18); }
.hero { position:relative; overflow:hidden; padding:clamp(1.35rem,3vw,2.5rem); border-radius:24px; background:linear-gradient(125deg,#142b4a 0%,#245c91 55%,#6555a8 100%); color:#fff; margin-bottom:1.5rem; border:1px solid rgba(255,255,255,.13); box-shadow:0 14px 35px rgba(24,52,91,.16); }
.hero h1,.hero p { color:#fff !important; margin-bottom:.4rem; }
.hero h1 { font-size:clamp(2rem,4vw,3.1rem); letter-spacing:-.035em; }
.hero p { opacity:.92; font-size:clamp(.98rem,1.5vw,1.12rem); max-width:55rem; }
.eyebrow { color:#dbeafe; font-size:.74rem; font-weight:800; letter-spacing:.14em; text-transform:uppercase; margin-bottom:.65rem; }
.section-intro { color:var(--text-color); opacity:.75; margin-top:-.4rem; margin-bottom:1.2rem; }
div[data-testid="stMetric"] { background:var(--secondary-background-color); border:1px solid rgba(128,128,128,.2); padding:1rem 1.1rem; border-radius:17px; box-shadow:0 5px 18px rgba(20,35,55,.045); }
div[data-testid="stMetricLabel"] { opacity:.78; }
div[data-testid="stForm"] { border:1px solid rgba(128,128,128,.2); border-radius:18px; padding:clamp(.8rem,2vw,1.35rem); background:var(--secondary-background-color); }
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius:17px; }
.stButton>button,.stFormSubmitButton>button { border-radius:12px; font-weight:650; min-height:2.9rem; transition:transform .15s ease, box-shadow .15s ease; }
.stButton>button:hover,.stFormSubmitButton>button:hover { transform:translateY(-1px); box-shadow:0 6px 16px rgba(30,70,120,.13); }
[data-testid="stDataFrame"] { border:1px solid rgba(128,128,128,.2); border-radius:13px; overflow:hidden; }
[data-testid="stTextInput"] input,[data-testid="stTextArea"] textarea { border-radius:10px; }
@media (max-width: 768px) {
  .block-container { padding:1rem .85rem 2rem; }
  .hero { border-radius:18px; margin-bottom:1.1rem; }
  .hero h1 { line-height:1.12; }
  h2 { font-size:1.35rem !important; }
  h3 { font-size:1.12rem !important; }
  div[data-testid="stMetric"] { padding:.75rem; }
  .stButton>button,.stFormSubmitButton>button { min-height:3rem; width:100%; }
  div[data-testid="stForm"] { padding:.85rem; }
  [data-testid="stDataFrame"] { max-width:100%; }
}
@media (max-width: 420px) {
  .block-container { padding-left:.65rem; padding-right:.65rem; }
  .hero { padding:1.15rem; }
}
</style>
""", unsafe_allow_html=True)


def page_header(kicker, title, subtitle):
    st.markdown(f'<div class="hero"><div class="eyebrow">{kicker}</div><h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def read_uploaded_image(uploaded_file):
    """Validate an optional JPG, PNG or WEBP image (maximum 5 MB)."""
    if uploaded_file is None:
        return None
    image_bytes = uploaded_file.getvalue()
    if len(image_bytes) > 5 * 1024 * 1024:
        raise ValueError("Please choose an image smaller than 5 MB.")
    if uploaded_file.type not in {"image/jpeg", "image/png", "image/webp"}:
        raise ValueError("Please upload a JPG, PNG or WEBP image.")
    try:
        from PIL import Image
        from io import BytesIO
        with Image.open(BytesIO(image_bytes)) as image:
            image.verify()
    except Exception as exc:
        raise ValueError("That file could not be read as an image. Please choose another picture.") from exc
    return image_bytes


def show_contact_action(report):
    contact = (report.get("contact") or "").strip()
    if not contact:
        return
    st.caption(f"Contact: {contact}")
    if re.fullmatch(r"[^@\\s]+@[^@\\s]+\\.[^@\\s]+", contact):
        st.link_button("✉️ Email reporter", f"mailto:{quote(contact, safe='@._+-')}")
    elif contact.lower().startswith(("https://", "http://")):
        st.link_button("↗ Open contact link", contact)
    elif sum(ch.isdigit() for ch in contact) >= 7:
        st.link_button("📞 Call reporter", f"tel:{quote(contact, safe='+0123456789')}")
    else:
        st.caption("Use the contact details above to reach the person who submitted this report.")


def show_report_card(report):
    with st.container(border=True):
        a, b = st.columns([4, 1])
        with a:
            st.markdown(f"**{report['item_name']}** · Report #{report['id']}")
            st.caption(f"{report['report_type']} · {report['category']} · {report['location']}")
        with b:
            st.markdown("🔴 **LOST**" if report["report_type"] == "Lost" else "🟢 **FOUND**")
        if report.get("image"):
            st.image(report["image"], caption=f"Photo of {report['item_name']}", use_container_width=True)
        st.write(report["description"])
        st.caption(f"Date: {report['date_lost_found']}")
        show_contact_action(report)


# -------------------- NAVIGATION --------------------
all_reports = get_reports()
lost_reports = [r for r in all_reports if r["report_type"] == "Lost"]
found_reports = [r for r in all_reports if r["report_type"] == "Found"]
PAGES = ["Home", "Report an item", "AI match finder", "Browse reports", "Admin dashboard", "About project"]
if "page_navigation" not in st.session_state:
    st.session_state["page_navigation"] = "Home"


def open_report_form(report_type):
    # Callback runs before the next script rerun, so changing the radio key is safe.
    st.session_state["quick_report_type"] = report_type
    st.session_state["page_navigation"] = "Report an item"


with st.sidebar:
    st.markdown("## 🔎 FindIt AI")
    st.caption("CAMPUS LOST & FOUND")
    page = st.radio("NAVIGATION", PAGES, key="page_navigation")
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
    st.markdown('<p class="section-intro">Lost something or found something on campus? Start here. You can also browse listings or explore AI-suggested matches.</p>', unsafe_allow_html=True)
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.markdown("### 🧳 Lost something?")
            st.write("Share the item details and where you last remember seeing it.")
            st.button(
                "🔴  Report a lost item",
                use_container_width=True,
                type="primary",
                on_click=open_report_form,
                args=("Lost",),
                key="home_lost_report",
            )
    with right:
        with st.container(border=True):
            st.markdown("### 🎁 Found something?")
            st.write("Register an item you found so its owner can look for it.")
            st.button(
                "🟢  Report a found item",
                use_container_width=True,
                on_click=open_report_form,
                args=("Found",),
                key="home_found_report",
            )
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
    default_type = st.session_state.get("quick_report_type", "Lost")
    categories = ["Electronics", "Books & stationery", "Bags", "Clothing", "ID cards", "Accessories", "Keys", "Bottles", "Other"]
    with st.form("report_form", clear_on_submit=True):
        report_type = st.radio("Report type", ["Lost", "Found"], horizontal=True, index=0 if default_type == "Lost" else 1)
        item_name = st.text_input("Item name", placeholder="e.g. Black water bottle")
        category = st.selectbox("Category", categories)
        description = st.text_area("Description", placeholder="Mention colour, brand, size, or distinctive features.", height=110)
        location = st.text_input("Campus location", placeholder="e.g. Central library")
        date_lost_found = st.date_input("Date lost / found", value=date.today())
        contact = st.text_input("Contact method", placeholder="e.g. student@example.com or +91 98765 43210")
        st.caption("Viewers can use the Email or Call button to contact you. Only share contact details you are comfortable making public.")
        object_picture = st.file_uploader(
            "Photo of the item (optional)", type=["jpg", "jpeg", "png", "webp"],
            help="A clear photo helps others recognise the item. Maximum size: 5 MB."
        )
        submitted = st.form_submit_button("Submit report", type="primary", use_container_width=True)
        if submitted:
            if not all([item_name.strip(), description.strip(), location.strip(), contact.strip()]):
                st.error("Please complete all text fields.")
            else:
                try:
                    image_bytes = read_uploaded_image(object_picture)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    report_id, owner_code = add_report(
                        report_type, item_name.strip(), category, description.strip(),
                        location.strip(), date_lost_found, contact.strip(), image_bytes
                    )
                    st.session_state.pop("quick_report_type", None)
                    st.success(f"Your report #{report_id} has been saved.")
                    st.info("Open AI match finder to check for possible matches.")
                    st.warning("Save this private report-removal code. You will need it to delete your report after the item is returned or found. It is shown only once.")
                    st.code(owner_code)
                    st.caption("Keep this code private. Anyone with the code can remove this report.")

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
            if selected.get("image"):
                st.image(selected["image"], caption=f"Photo of {selected['item_name']}", use_container_width=True)
            st.write(selected["description"])
            show_contact_action(selected)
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
                        if item.get("image"):
                            st.image(item["image"], caption=f"Photo of {item['item_name']}", use_container_width=True)
                        st.write(item["description"])
                        show_contact_action(item)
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

    st.divider()
    st.markdown("### Item found or returned?")
    st.write("Remove your own listing when the item has been returned or the search is over. Enter the report ID and the private code shown after submission.")
    with st.form("remove_own_report_form"):
        own_report_id = st.number_input("Your report ID", min_value=1, step=1, value=1)
        own_report_code = st.text_input("Private report-removal code", type="password")
        remove_own_clicked = st.form_submit_button("Delete my report", type="primary", use_container_width=True)
    if remove_own_clicked:
        if not own_report_code.strip():
            st.error("Enter the private report-removal code.")
        elif remove_own_report(int(own_report_id), own_report_code):
            st.success("Your report has been deleted.")
            st.rerun()
        else:
            st.error("The report ID or private code is incorrect. Your report has not been deleted.")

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
