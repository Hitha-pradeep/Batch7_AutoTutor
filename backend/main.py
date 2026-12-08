import logging
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from database import init_db, increment_login_count
from auth import register_user, authenticate_user, create_token
from schemas import RegisterRequest, LoginRequest
from routers import quiz, code_understanding, practice, debugging, performance, core_subjects

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("autotutor")

app = FastAPI(title="Offline Auto-Tutor Agentic System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

app.include_router(quiz.router)
app.include_router(code_understanding.router)
app.include_router(practice.router)
app.include_router(debugging.router)
app.include_router(performance.router)
app.include_router(core_subjects.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # IMPORTANT: Starlette's built-in fallback for unhandled exceptions returns
    # a response BEFORE CORSMiddleware runs, so the browser sees no
    # Access-Control-Allow-Origin header and reports it as "Failed to fetch"
    # instead of the real error. Registering a handler here routes it through
    # CORSMiddleware properly, so the frontend gets a real, readable error.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    detail = str(exc) or exc.__class__.__name__
    return JSONResponse(status_code=500, content={"detail": f"Server error: {detail[:400]}"})


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register")
def register(req: RegisterRequest):
    if not req.username.strip() or not req.password:
        raise HTTPException(400, "Username and password are required")
    user = register_user(req.username.strip(), req.password)
    token = create_token(user["id"], user["username"])
    return {"token": token, "username": user["username"]}


@app.post("/api/auth/login")
def login(req: LoginRequest):
    user = authenticate_user(req.username.strip(), req.password)
    login_count = increment_login_count(user["id"])
    token = create_token(user["id"], user["username"])
    return {"token": token, "username": user["username"], "login_count": login_count}
