from app.database import SessionLocal
from app.models.plan import Addon

db = SessionLocal()
for r in db.query(Addon).order_by(Addon.sort_order).all():
    print(r.slug, r.feature_key, r.quantity, r.price, r.is_active)
db.close()
