from fastapi import FastAPI, status

app = FastAPI(title="Cinema API")


@app.get("/health", status_code=status.HTTP_200_OK)
def check_health():
    return {"status": "ok"}
