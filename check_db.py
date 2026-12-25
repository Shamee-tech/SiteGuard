from database.connection import SessionLocal
from database.models import Website, MonitoringLog, Incident

db = SessionLocal()

websites = db.query(Website).all()

for website in websites:
    print(f"\nWebsite: {website.name}")

    logs = db.query(MonitoringLog).filter(
        MonitoringLog.website_id == website.id
    ).order_by(
        MonitoringLog.id.desc()
    ).limit(5).all()

    print("Latest monitoring results:")
    for log in logs:
        print(f"  {log.status} - {log.checked_at}")

    incidents = db.query(Incident).filter(
        Incident.website_id == website.id
    ).all()

    print(f"Incidents found: {len(incidents)}")

db.close()