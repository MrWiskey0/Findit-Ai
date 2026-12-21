import streamlit as st
import sqlite3
from datetime import datetime
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# -------------------- PAGE SETTINGS --------------------
st.set_page_config(page_title="FindIt AI | Campus Lost & Found", page_icon="🔎", layout="wide")

DB_NAME = "findit.db"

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

def add_report(report_type, item_name, category, description, location,
               date_lost_found, contact):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO reports
            (report_type, item_name, category, description, location,
             date_lost_found, contact, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (report_type, item_name, category, description, location,
              str(date_lost_found), contact, datetime.now().isoformat(timespec="minutes")))
        conn.commit()

def get_reports(report_type=None):
    with get_connection() as conn:
        if report_type:
            rows = conn.execute(
                "SELECT id, report_type, item_name, category, description, location, "
                "date_lost_found, contact, created_at FROM reports "
                "WHERE report_type=? ORDER BY id DESC", (report_type,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, report_type, item_name, category, description, location, "
                "date_lost_found, contact, created_at FROM reports ORDER BY id DESC"
            ).fetchall()
    columns = ["id", "report_type", "item_name", "category", "description",
               "location", "date_lost_found", "contact", "created_at"]
    return [dict(zip(columns, row)) for row in rows]

create_table()

# -------------------- AI MATCHING --------------------
def find_matches(report, candidates):
    """Compare one report with reports of the opposite type using TF-IDF + cosine similarity."""
    if not candidates:
        return []

    def make_text(item):
        return " ".join([
            item["item_name"], item["category"], item["description"], item["location"]
        ]).lower()

    documents = [make_text(report)] + [make_text(item) for item in candidates]

    # TF-IDF converts text into weighted numerical vectors.
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform(documents)
    except ValueError:
        return []

    # Cosine similarity compares the first report with every candidate.
    scores = cosine_similarity(matrix[0:1], matrix[1:]).flatten()

    results = []
    for item, score in zip(candidates, scores):
        results.append((item, float(score)))
    results.sort(key=lambda x: x[1], reverse=True)
    return results

# -------------------- USER INTERFACE --------------------
st.markdown("""
<style>
.main {background-color: #f7f9fc;}
.hero {
    padding: 1.4rem 1.6rem; border-radius: 18px;
    background: linear-gradient(115deg, #142b4a, #2764a5);
    color: white; margin-bottom: 1rem;
}
.hero h1 {color: white; margin-bottom: .2rem;}
.hero p {color: #e8f1ff; font-size: 1.05rem;}
.small-note {color: #64748b; font-size: .88rem;}
div[data-testid="stMetric"] {
    background: white; border: 1px solid #e5eaf1;
    padding: 12px; border-radius: 12px;
}
</style>
<div class="hero">
  <h1>🔎 FindIt AI</h1>
  <p>Lost something on campus? Let intelligent matching help you find it.</p>
</div>
""", unsafe_allow_html=True)

all_reports = get_reports()
lost_reports = [r for r in all_reports if r["report_type"] == "Lost"]
found_reports = [r for r in all_reports if r["report_type"] == "Found"]

m1, m2, m3 = st.columns(3)
m1.metric("Total reports", len(all_reports))
m2.metric("Lost items", len(lost_reports))
m3.metric("Found items", len(found_reports))

page = st.sidebar.radio("Navigate", [
    "Home", "Report an item", "AI match finder", "Browse reports", "About project"
])
st.sidebar.caption("First-semester engineering mini project")
st.sidebar.info("Prototype note: use test data during classroom demonstrations. Do not publish personal contact details.")

if page == "Home":
    st.subheader("Welcome to your campus lost & found desk")
    st.write("FindIt AI compares lost-item and found-item descriptions and suggests possible matches.")
    a, b = st.columns(2)
    with a:
        st.markdown("### 🧳 Lost something?")
        st.write("Submit the item name, description and last-seen location.")
    with b:
        st.markdown("### 🎁 Found something?")
        st.write("Register an item so its owner may discover it.")
    st.markdown("---")
    st.subheader("How it works")
    st.write("1. Submit a lost or found report.")
    st.write("2. The system stores the report in its local database.")
    st.write("3. The AI compares text descriptions using TF-IDF and cosine similarity.")
    st.write("4. Review possible matches and verify ownership before returning an item.")
    st.caption("AI suggestions are not identity or ownership verification.")

elif page == "Report an item":
    st.subheader("Submit a lost or found report")
    with st.form("report_form", clear_on_submit=True):
        report_type = st.radio("Report type", ["Lost", "Found"], horizontal=True)
        item_name = st.text_input("Item name", placeholder="e.g. Black water bottle")
        category = st.selectbox("Category", [
            "Electronics", "Books & stationery", "Bags", "Clothing",
            "ID cards", "Accessories", "Keys", "Bottles", "Other"
        ])
        description = st.text_area(
            "Description",
            placeholder="Describe colour, brand, size or other identifying features."
        )
        location = st.text_input("Campus location", placeholder="e.g. Central library")
        date_lost_found = st.date_input("Date lost / found")
        contact = st.text_input(
            "Contact method (use a demo email or supervised campus contact)",
            placeholder="e.g. student@example.edu"
        )
        submitted = st.form_submit_button("Submit report", type="primary")

        if submitted:
            if not all([item_name.strip(), description.strip(), location.strip(), contact.strip()]):
                st.error("Please complete all text fields.")
            else:
                add_report(report_type, item_name.strip(), category,
                           description.strip(), location.strip(),
                           date_lost_found, contact.strip())
                st.success("Your report has been saved.")
                st.info("Open AI match finder to check for possible matches.")

elif page == "AI match finder":
    st.subheader("AI-powered match finder")
    if not all_reports:
        st.info("There are no reports yet. Add a few sample lost and found reports first.")
    else:
        choices = {f'#{r["id"]} · {r["report_type"]} · {r["item_name"]}': r
                   for r in all_reports}
        selected_label = st.selectbox("Choose a report to find a match for", list(choices.keys()))
        selected = choices[selected_label]
        opposite_type = "Found" if selected["report_type"] == "Lost" else "Lost"
        candidates = [r for r in all_reports if r["report_type"] == opposite_type]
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
                    percent = round(score * 100, 1)
                    with st.container(border=True):
                        st.markdown(f"**{item['item_name']}**  ·  Report #{item['id']}")
                        st.write(f"Category: {item['category']}  |  Location: {item['location']}")
                        st.write(f"Description: {item['description']}")
                        st.progress(min(score, 1.0), text=f"Text similarity: {percent}%")
                        st.caption(f"Contact: {item['contact']}")
                if shown == 0:
                    st.warning("No text overlap was found. Try a more detailed description.")
                st.caption("Similarity is a ranking signal, not a probability. Always verify the item with its owner.")

elif page == "Browse reports":
    st.subheader("Browse campus reports")
    filter_type = st.selectbox("Filter reports", ["All", "Lost", "Found"])
    filtered = all_reports if filter_type == "All" else [
        r for r in all_reports if r["report_type"] == filter_type
    ]
    if not filtered:
        st.info("No reports in this category yet.")
    for r in filtered:
        with st.container(border=True):
            tag = "🔴 LOST" if r["report_type"] == "Lost" else "🟢 FOUND"
            st.markdown(f"**{tag} · {r['item_name']}**  (Report #{r['id']})")
            st.write(f"Category: {r['category']} · Location: {r['location']}")
            st.write(r["description"])
            st.caption(f"Date: {r['date_lost_found']} · Contact: {r['contact']}")

elif page == "About project":
    st.subheader("About FindIt AI")
    st.write("""
    **FindIt AI** is a software-only academic prototype for campus lost-and-found
    management. It uses TF-IDF text vectorization and cosine similarity to rank
    descriptions from opposite report types.
    """)
    st.markdown("**AI workflow**")
    st.code("Text descriptions → TF-IDF vectors → Cosine similarity → Ranked suggestions")
    st.markdown("**Limitations**")
    st.write("- Matching depends on the words users enter.")
    st.write("- A high similarity score does not prove ownership.")
    st.write("- The prototype does not authenticate student identities.")
    st.write("- Use dummy contact information in public demonstrations.")
    st.markdown("**Future enhancements**")
    st.write("- Image-based item recognition.")
    st.write("- College login and administrator approval.")
    st.write("- Email notifications for likely matches.")
    st.write("- Report expiry and item-return status.")
