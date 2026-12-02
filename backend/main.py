"""Main FastAPI application for Freelancer Lead Discovery Platform."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.auth.routes import router as auth_router

app = FastAPI(
    title="Freelancer Lead Discovery Platform",
    description="SaaS platform for freelancers to find and manage leads",
    version="0.1.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth_router, prefix="/api/auth")

@app.get("/")
def root():
    return {"message": "Freelancer Lead Discovery Platform API", "version": "0.1.0"}