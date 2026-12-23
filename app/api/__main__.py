"""개발용 실행 진입점: ``python -m app.api``."""
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.api.app:create_app", factory=True, host="127.0.0.1", port=8000)
