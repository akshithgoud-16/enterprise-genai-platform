from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.assistants import router as assistants_router
from app.api.auth import router as auth_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.onboarding import router as onboarding_router
from app.api.organizations import router as organizations_router

app = FastAPI(
    title="Enterprise GenAI Platform API",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.on_event("startup")
def startup():
    print("Startup event executed")


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(onboarding_router)
app.include_router(organizations_router)
app.include_router(assistants_router)
app.include_router(documents_router)


@app.get("/")
def root():
    return {
        "message": "Enterprise GenAI Platform API"
    }