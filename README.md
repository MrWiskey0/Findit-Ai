# FindIt AI — Campus Lost & Found System

## What it does
A beginner-friendly Streamlit web app where users submit lost/found item reports.
TF-IDF and cosine similarity compare descriptions and rank possible matches.

## Run it (Windows)
1. Install Python 3.10 or newer from https://www.python.org/
2. Open Command Prompt inside this folder.
3. Run: `py -m venv .venv`
4. Run: `.venv\Scripts\activate`
5. Run: `pip install -r requirements.txt`
6. Run: `streamlit run app.py`
7. A browser tab opens with the application.

## Run it (Mac/Linux)
1. Create environment: `python3 -m venv .venv`
2. Activate: `source .venv/bin/activate`
3. Install: `pip install -r requirements.txt`
4. Start: `streamlit run app.py`

## Demo data
Create these reports using the Report an item page:
- Lost: Black water bottle; category Bottles; description "Black Milton water bottle with a silver cap, lost near central library"; location "Central library".
- Found: Milton bottle; category Bottles; description "Found a black water bottle with silver lid outside the library"; location "Central library entrance".
- Lost: Blue notebook; category Books & stationery; description "Blue engineering mathematics notebook with spiral binding"; location "Block A classroom".
- Found: Notebook; category Books & stationery; description "Blue spiral notebook found in classroom in Block A"; location "Block A classroom".

Then open AI match finder, select a report and click Find possible matches.

## Important
- `findit.db` is created automatically the first time the app runs.
- Similarity is not a probability and does not prove ownership.
- Use test contact details for classroom demos. Do not collect or publish sensitive personal information.
- This is a prototype, not a production-grade campus service.
