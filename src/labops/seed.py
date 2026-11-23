from pathlib import Path
import os
from sqlalchemy import select, text
from .auth import password_hash
from .config import ROOT
from .database import Lab, Membership, User
from .onboarding import prepare_bundle, onboard


def seed(db, settings, embedder):
    with db.session() as session:
        if db.is_postgres:
            session.execute(text("SELECT pg_advisory_xact_lock(76843013)"))
        if settings.seed_demo:
            identities = [("aarav@labops.demo", "Aarav Menon", False), ("meera@labops.demo", "Meera Nair", True)]
        elif os.getenv("LABOPS_ADMIN_EMAIL") and os.getenv("LABOPS_ADMIN_PASSWORD"):
            if len(os.environ["LABOPS_ADMIN_PASSWORD"]) < 14:
                raise ValueError("Administrator password must contain at least 14 characters")
            identities = [(os.environ["LABOPS_ADMIN_EMAIL"], "Lab administrator", True)]
        else:
            identities = []
        users = []
        for email, name, admin in identities:
            user = session.scalar(select(User).where(User.email == email))
            if not user:
                user = User(email=email, name=name, is_admin=admin,
                    password_hash=password_hash("labops-demo" if settings.seed_demo else os.environ["LABOPS_ADMIN_PASSWORD"]))
                session.add(user)
                session.flush()
            users.append(user)
        if not settings.seed_demo:
            return
        admin = next(user for user in users if user.is_admin)
        for slug in ["music", "robotics"]:
            folder = ROOT / "examples" / slug
            if not session.get(Lab, slug):
                documents = [(path.name, path.read_bytes()) for path in sorted(folder.glob("*.md"))]
                bundle = prepare_bundle((folder / "lab.yaml").read_text(), (folder / "inventory.csv").read_text(), documents, embedder)
                onboard(session, bundle, embedder, admin.id)
            for user in users:
                if not session.get(Membership, (user.id, slug)):
                    session.add(Membership(user_id=user.id, lab_id=slug, role="manager" if user.is_admin else "student"))
