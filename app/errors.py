import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError
from starlette.exceptions import HTTPException

log = logging.getLogger("bookstack")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def not_found(what: str) -> AppError:
    return AppError(404, "not_found", f"{what} not found")


def body(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    error = {"code": code, "message": message}
    if details:
        error["details"] = details
    return JSONResponse({"error": error}, status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(_: Request, e: AppError):
        headers = {"WWW-Authenticate": "Bearer"} if e.status == 401 else None
        return body(e.status, e.code, e.message, headers=headers)

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, e: RequestValidationError):
        # never echo the submitted input: it can contain a password
        details = [{"field": ".".join(map(str, x["loc"])), "message": x["msg"]} for x in e.errors()]
        return body(422, "validation_error", "Request validation failed", details)

    @app.exception_handler(HTTPException)
    def http_error(_: Request, e: HTTPException):
        code = {401: "unauthorized", 404: "not_found", 405: "method_not_allowed"}.get(e.status_code, "http_error")
        return body(e.status_code, code, str(e.detail), headers=e.headers)

    @app.exception_handler(IntegrityError)
    def conflict(_: Request, e: IntegrityError):
        return body(409, "conflict", "The request conflicts with existing data")

    @app.exception_handler(DataError)
    def bad_data(_: Request, e: DataError):
        return body(422, "validation_error", "A value is out of range or contains invalid characters")

    @app.exception_handler(Exception)
    def unexpected(_: Request, e: Exception):
        log.exception("Unhandled error", exc_info=e)
        return body(500, "internal_error", "Something went wrong")
