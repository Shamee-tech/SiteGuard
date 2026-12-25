
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Website B")

failure_mode = False


@app.get("/")
def home():
    if failure_mode:
        raise HTTPException(
            status_code=503,
            detail="Website B is unavailable"
        )

    return {
        "website": "Website B",
        "status": "Healthy"
    }


@app.get("/health")
def health():
    if failure_mode:
        raise HTTPException(
            status_code=503,
            detail="Service Unavailable"
        )

    return {
        "status": "UP",
        "http_status": 200
    }


@app.post("/simulate-failure")
def simulate_failure():
    global failure_mode
    failure_mode = True

    return {"status": "DOWN"}


@app.post("/restore")
def restore_website():
    global failure_mode
    failure_mode = False

    return {"status": "UP"}
