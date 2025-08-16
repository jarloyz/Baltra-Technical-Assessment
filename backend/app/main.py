from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .logging_config import setup_logging
from .db import engine, Base
from . import models
from .routes import schedules, contacts, groups, webhook # Import new routers
from .routes import seed
from .routes import logs as logs_route
from .routes import jobs as jobs_route

# Create database tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="WhatsApp Scheduler API",
    description=(
        "REST API to manage contacts, groups, and schedule WhatsApp messages.\n\n"
        "Notes:\n"
        "- Phone numbers are stored normalized (digits only, without '+').\n"
        "- Outgoing 'to' is sent without '+' for both text and template messages.\n"
        "- Configure template/text mode via env: WHATSAPP_DEFAULT_TYPE=template|text.\n"
        "- See /api/logs to retrieve recent API/worker logs."
    ),
    version="0.1.0",
)

# Initialize logging to file + stdout
setup_logging(service="api")

# CORS: allow frontend origins (dev/demo)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(schedules.router, prefix="/api", tags=["schedules"])
app.include_router(contacts.router, prefix="/api", tags=["contacts"]) # New
app.include_router(groups.router, prefix="/api", tags=["groups"])     # New
app.include_router(webhook.router, prefix="/api", tags=["webhook"])   # New
app.include_router(seed.router, prefix="/api", tags=["seed"])         # New
app.include_router(logs_route.router, prefix="/api", tags=["logs"])    # New
app.include_router(jobs_route.router, prefix="/api", tags=["jobs"])    # New

# Scheduler runs only in worker.py to avoid duplicate job execution

@app.get("/")
async def root():
    return {"message": "Welcome to the WhatsApp Scheduler API"}

@app.get("/health") # New health endpoint
async def health_check():
    return {"status": "ok"}
