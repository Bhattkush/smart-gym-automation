import logging

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.blocking import BlockingScheduler

from .automation import tick
from .db import engine

logging.basicConfig(level=logging.INFO)


def run():
    # APScheduler's persistent job store is owned by one process at a time.
    with engine.connect() as connection:
        if engine.dialect.name != "postgresql":
            raise SystemExit("The production worker requires PostgreSQL")
        if not connection.exec_driver_sql("SELECT pg_try_advisory_lock(721986275)").scalar():
            raise SystemExit("A reminder scheduler is already running")
        connection.commit()
        scheduler = BlockingScheduler(jobstores={"default": SQLAlchemyJobStore(engine=engine)},
                                      timezone="Asia/Kolkata")
        scheduler.add_job(tick, "interval", seconds=30, id="automation", replace_existing=True,
                          coalesce=True, max_instances=1, misfire_grace_time=300)
        # A startup tick picks up outstanding jobs after process downtime.
        try:
            tick()
        except Exception:
            logging.exception("Initial reminder tick failed")
        scheduler.start()


if __name__ == "__main__":
    run()
