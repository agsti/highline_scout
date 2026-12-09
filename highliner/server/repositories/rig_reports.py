"""Small transactional store for anonymous reports from the zone popup."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256

from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class RigReport(Base):
    __tablename__ = "rig_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    longitude: Mapped[float]
    latitude: Mapped[float]
    created_at: Mapped[datetime]
    sender: Mapped[str | None] = mapped_column(index=True)


def save_report(engine: Engine, lon: float, lat: float, client: str) -> bool:
    sender = sha256(client.encode()).hexdigest()
    with Session(engine) as session, session.begin():
        # Serialize the quota check and insert across all API workers.
        if engine.dialect.name == "postgresql":
            session.execute(text("SELECT pg_advisory_xact_lock(9123417)"))
        else:
            session.execute(text("BEGIN IMMEDIATE"))
        Base.metadata.create_all(session.connection())
        now = datetime.now(UTC).replace(tzinfo=None)
        cutoff = now - timedelta(hours=1)
        session.execute(update(RigReport).where(
            RigReport.created_at <= cutoff, RigReport.sender.is_not(None)
        ).values(sender=None))
        recent = select(RigReport).where(RigReport.sender == sender)
        duplicate = recent.where(RigReport.longitude == lon, RigReport.latitude == lat)
        if session.scalar(duplicate.limit(1)) is not None:
            return True
        count = select(func.count()).select_from(recent.subquery())
        if session.execute(count).scalar_one() >= 5:
            return False
        session.add(RigReport(longitude=lon, latitude=lat, created_at=now,
                              sender=sender))
        return True
