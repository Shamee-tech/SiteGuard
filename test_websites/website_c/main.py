from fastapi import FastAPI, HTTPException
import time

app = FastAPI(title="Website C")

failure_mode = False
slow_mode = False


@app.get("/")
def home():
    if failure_mode:
        raise HTTPException(
            status_code=503,
            detail="Website C is unavailable"
        )

    if slow_mode:
        time.sleep(5)

    return {
        "website": "Website C",
        "status": "Healthy",
        "message": "Welcome to Website C!"
    }


@app.get("/health")
def health():
    if failure_mode:
        raise HTTPException(
            status_code=503,
            detail="Service Unavailable"
        )

    if slow_mode:
        time.sleep(5)

    return {
        "website": "Website C",
        "status": "UP",
        "http_status": 200
    }


@app.post("/simulate-failure")
def simulate_failure():
    global failure_mode
    failure_mode = True
    return {"website": "Website C", "status": "DOWN"}


@app.post("/simulate-slow")
def simulate_slow():
    global slow_mode
    slow_mode = True
    return {"website": "Website C", "status": "SLOW"}


@app.post("/restore")
def restore_website():
    global failure_mode, slow_mode
    failure_mode = False
    slow_mode = False
    return {"website": "Website C", "status": "UP"}