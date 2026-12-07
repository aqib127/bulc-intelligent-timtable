from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.v1.router import api_router

app = FastAPI(
    title="IUTSOS - BULC",
    description=(
        "Intelligent University Timetable Scheduling "
        "and Optimization System for Bahria University "
        "Lahore Campus."
    ),
    version="1.0.0",
)

# Allow communication with the React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register all API routers under /api/v1
app.include_router(api_router)


@app.get("/")
async def root():
    return {
        "message": "Welcome to IUTSOS - BULC",
        "application": settings.APP_NAME,
        "campus": "Bahria University Lahore Campus",
        "version": "1.0.0",
        "status": "running",
    }


@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "campus": "Bahria University Lahore Campus",
    }