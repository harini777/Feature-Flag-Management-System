import os

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth_routes import router as auth_router
from app.api.flag_routes import evaluation_router, router

app = FastAPI(
    title="Feature Flag Management System",
    version="1.0.0"
)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip() and origin.strip() != "*"
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Registration-Key"],
)


@app.exception_handler(RequestValidationError)
async def validate_request(request: Request, error: RequestValidationError):
    if request.url.path.startswith("/auth/"):
        # Authentication bodies can contain passwords, including in validation errors.
        errors = [
            {key: value for key, value in detail.items() if key != "input"}
            for detail in error.errors()
        ]
        error = RequestValidationError(errors)
    return await request_validation_exception_handler(request, error)


@app.get("/")
def home():
    return {
        "message": "Feature flag management system is running"
    }


app.include_router(router)
app.include_router(auth_router)
app.include_router(evaluation_router)
