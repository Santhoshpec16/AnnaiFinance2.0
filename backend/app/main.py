from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    auth,
    owners,
    customers,
    accounts,
    collections,
    dashboard,
    reports,
    chit_group,
    chit_account,
    chit_collection,
)


app = FastAPI(
    title="AnnaiFinance API",
    description="Backend API for lending and daily collection management.",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Authentication endpoints
app.include_router(
    auth.router,
    prefix="/api"
)

# Owner management endpoints
app.include_router(
    owners.router,
    prefix="/api"
)

# Customer management endpoints
app.include_router(
    customers.router,
    prefix="/api"
)

# Account management endpoints
app.include_router(
    accounts.router,
    prefix="/api"
)

# Collection management endpoints
app.include_router(
    collections.router,
    prefix="/api"
)

# Dashboard endpoints
app.include_router(
    dashboard.router,
    prefix="/api"
)

# Operational reports endpoints
app.include_router(
    reports.router,
    prefix="/api"
)

# Chit Fund group management endpoints
app.include_router(
    chit_group.router,
    prefix="/api"
)

# Chit Fund account management endpoints
app.include_router(
    chit_account.router,
    prefix="/api"
)

# Chit Fund collection & payment history endpoints
app.include_router(
    chit_collection.router,
    prefix="/api"
)


@app.get("/")
def root():
    return {
        "message": "Welcome to AnnaiFinance API",
        "status": "running"
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "application": "AnnaiFinance"
    }