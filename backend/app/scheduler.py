from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.executors.asyncio import AsyncIOExecutor
from .config import settings

jobstores = {
    'default': SQLAlchemyJobStore(url=settings.DATABASE_URL)
}
executors = {
    # Critical: use AsyncIOExecutor so coroutine jobs (async def) actually run/await
    'default': AsyncIOExecutor()
}
job_defaults = {
    'coalesce': True,
    'max_instances': 3,
    'misfire_grace_time': 300,
}

scheduler = AsyncIOScheduler(jobstores=jobstores, executors=executors, job_defaults=job_defaults)
