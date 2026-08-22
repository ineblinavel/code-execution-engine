from fastapi import FastAPI

from api.routers import problems

app = FastAPI(title="Code Execution Engine", version="0.1.0")
app.include_router(problems.router)
