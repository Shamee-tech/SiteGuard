from database.connection import Base, engine
from database import models


# Create all database tables
Base.metadata.create_all(bind=engine)

print("SiteGuard database and tables created successfully!")