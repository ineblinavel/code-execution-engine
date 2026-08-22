from fastapi import FastAPI

from api.routers import problems, submissions

app = FastAPI(title="Code Execution Engine", version="0.1.0")
app.include_router(problems.router)
app.include_router(submissions.router)
