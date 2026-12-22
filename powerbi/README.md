# Power BI (optional)

This folder is reserved for Power BI Desktop files (`.pbix`).

## Current status
Empty — no `.pbix` report has been saved here yet.

## How to use Power BI with this project
1. Open **Power BI Desktop**
2. **Get data → Excel workbook** → select `../data/youtube_data_analytics.xlsx`
3. Load sheets: `Channels`, `Live_Videos`, `Data_Quality`, `Collection_Log`, `Channel_History`
4. Build visuals, then **File → Save As** → save here as e.g. `youtube_analytics.pbix`
5. To expose on the web: **Publish** to Power BI Service, then **File → Embed report → Publish to web** (or share via workspace)

## Browser dashboard (already set up)
For a local browser UI without Power BI, run Streamlit from the project root:

```powershell
.\venv\Scripts\streamlit.exe run python/dashboard.py
```

Then open http://localhost:8501
