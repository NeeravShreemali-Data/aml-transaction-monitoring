"""Run the whole pipeline in order: build the database, run the tuning study,
build the alert table and Power BI exports, then draw the charts.

    python run_pipeline.py
"""
from src.aml import analysis, build_db, charts, queue

if __name__ == "__main__":
    build_db.build()
    analysis.main()
    queue.main()
    charts.main()
