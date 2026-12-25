
from fastapi import FastAPI

app = FastAPI(title="Website A")


@app.get("/")
def home():
    return {
        "website": "Website A",
        "status": "Healthy",
        "message": "Welcome to Website A!"
    }


@app.get("/health")
def health():
    return {
        "status": "UP",
        "http_status": 200
    }
