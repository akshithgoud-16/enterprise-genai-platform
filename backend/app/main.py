from fastapi import FastAPI

app = FastAPI(
    title="Enterprise GenAI Platform API",
    description="Backend API for Enterprise GenAI Platform",
    version="1.0.0"
)


@app.get("/")
def root():
    return {
        "message": "Welcome to Enterprise GenAI Platform API 🚀"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }