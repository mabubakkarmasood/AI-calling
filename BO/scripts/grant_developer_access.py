"""
One-off: grant a developer full platform access.
- Admin panel: role super_admin (all admin routes).
- Main app: tenant + user if missing (verified email, role admin).

Usage (from backend dir, with DB reachable):
  python scripts/grant_developer_access.py developer@example.com

With explicit password (sets/updates both admin and app user when provided):
  python scripts/grant_developer_access.py developer@example.com --password 'SecurePass123!'
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys

_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from app.database import SessionLocal  # noqa: E402
from app.models.admin_user import AdminUser  # noqa: E402
from app.models.plan import Plan  # noqa: E402
from app.models.tenant import Tenant  # noqa: E402
from app.models.user import User  # noqa: E402
from app.utils.auth_utils import hash_password  # noqa: E402


def _best_plan_slug(db) -> str:
    plans = db.query(Plan).filter(Plan.is_active == True).all()  # noqa: E712
    if not plans:
        return "free"
    return max(
        plans,
        key=lambda p: (len(p.features or []), float(p.price_monthly or 0)),
    ).slug


def main() -> None:
    parser = argparse.ArgumentParser(description="Grant developer full admin + tenant access.")
    parser.add_argument("email", help="Email address")
    parser.add_argument(
        "--password",
        help="Password: applied to new accounts; if supplied, also updates existing admin + user.",
    )
    args = parser.parse_args()
    email = args.email.strip().lower()
    generated = secrets.token_urlsafe(16)
    pwd = args.password or generated

    db = SessionLocal()
    try:
        admin = db.query(AdminUser).filter(AdminUser.email == email).first()
        user = db.query(User).filter(User.email == email).first()

        if admin:
            admin.role = "super_admin"
            admin.permissions = []
            admin.is_active = True
            if args.password:
                admin.password_hash = hash_password(pwd)
            print(f"[admin] super_admin: {email} (password {'updated' if args.password else 'unchanged'})")
        else:
            db.add(
                AdminUser(
                    email=email,
                    password_hash=hash_password(pwd),
                    full_name="Developer",
                    role="super_admin",
                    permissions=[],
                    is_active=True,
                )
            )
            print(f"[admin] Created super_admin: {email}")

        if user:
            user.is_active = True
            user.email_verified = True
            user.role = "admin"
            user.full_platform_access = True
            if args.password:
                user.password_hash = hash_password(pwd)
            print(f"[app] Tenant user active, verified, full main-app access: {email} (password {'updated' if args.password else 'unchanged'})")
        else:
            slug = _best_plan_slug(db)
            tenant = Tenant(
                name=f"Developer - {email.split('@')[0]}",
                subscription_plan=slug,
            )
            db.add(tenant)
            db.flush()
            db.add(
                User(
                    tenant_id=tenant.id,
                    email=email,
                    password_hash=hash_password(pwd),
                    full_name="Developer",
                    role="admin",
                    email_verified=True,
                    is_active=True,
                    full_platform_access=True,
                )
            )
            print(f"[app] Created tenant + user (plan: {slug})")

        db.commit()

        print()
        if not args.password and (not admin or not user):
            print("Use this password for newly created account(s):")
            print(f"  {pwd}")
        elif args.password:
            print("Password (as you set) applies to admin and/or app user where updated.")
            print(f"  {pwd}")
        else:
            print("Both accounts already existed; passwords unchanged. Use --password to reset both.")
        print()
        print(f"  Email: {email}")
        print("  Admin: /admin")
        print("  App:   /login")
    except Exception as e:
        db.rollback()
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
