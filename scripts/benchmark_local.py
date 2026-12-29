"""k6-compatible tracking benchmark guidance & local Python latency profiler."""

from __future__ import annotations

import statistics
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import Shipment, ShipmentEvent, ShipmentStatus, User, UserRole
from app.db.session import get_db
from app.main import create_app


def percentile(sorted_values: list[float], pct: float) -> float:
    idx = min(len(sorted_values) - 1, max(0, int(round((pct / 100.0) * (len(sorted_values) - 1)))))
    return sorted_values[idx]


def main(iterations: int = 200) -> None:
    import tempfile
    from datetime import UTC, datetime, timedelta
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "bench.db"
        settings = Settings(
            _env_file=None,
            app_env="test",
            database_url=f"sqlite:///{db_path}",
            jwt_secret_key="bench-secret-key-minimum-32-bytes-long-value",
            rate_limit_enabled=False,
        )
        engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        with session_local() as db:
            user = User(
                email="bench@courierflow.local",
                full_name="Bench Customer",
                password_hash=hash_password("StrongPass123!"),
                role=UserRole.CUSTOMER,
            )
            db.add(user)
            db.flush()
            shipment = Shipment(
                tracking_number="CF-261229-BENCH001",
                customer_id=user.id,
                status=ShipmentStatus.IN_TRANSIT,
                origin_city="Addis Ababa",
                destination_city="Adama",
                recipient_name="Hidden",
                recipient_phone="+251900000000",
                package_weight_kg=2.5,
                declared_value_usd=80.0,
                priority="express",
                sla_due_at=datetime.now(UTC) + timedelta(hours=12),
                version=2,
            )
            db.add(shipment)
            db.flush()
            db.add(
                ShipmentEvent(
                    shipment_id=shipment.id,
                    actor_id=user.id,
                    previous_status=None,
                    new_status=ShipmentStatus.IN_TRANSIT.value,
                    hub_city="Modjo",
                    note="In transit",
                )
            )
            db.commit()

        app = create_app(settings)
        import logging

        logging.disable(logging.CRITICAL)

        def override_db():
            s = session_local()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = override_db

        latencies_ms: list[float] = []
        with TestClient(app) as client:
            # Warm cache once
            first = client.get("/api/v1/tracking/CF-261229-BENCH001")
            assert first.status_code == 200
            for _ in range(iterations):
                t0 = time.perf_counter()
                res = client.get("/api/v1/tracking/CF-261229-BENCH001")
                assert res.status_code == 200
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        latencies_ms.sort()
        print(f"Local in-process benchmark ({iterations} warm GET /tracking requests, SQLite):")
        print(f"  mean : {statistics.mean(latencies_ms):.2f} ms")
        print(f"  p50  : {percentile(latencies_ms, 50):.2f} ms")
        print(f"  p95  : {percentile(latencies_ms, 95):.2f} ms")
        print(f"  p99  : {percentile(latencies_ms, 99):.2f} ms")
        engine.dispose()


if __name__ == "__main__":
    main()
