"""Consistent JSON error responses: {"error": {"code", "message", "fields"?}}."""
from flask import jsonify
from werkzeug.exceptions import HTTPException


class APIError(Exception):
    def __init__(self, status, message, code=None, fields=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code or {
            400: "bad_request", 401: "unauthorized", 403: "forbidden",
            404: "not_found", 409: "conflict", 422: "validation_error",
        }.get(status, "error")
        self.fields = fields


class ValidationError(APIError):
    def __init__(self, fields, message="Some fields are invalid."):
        super().__init__(422, message, fields=fields)


def error_response(status, code, message, fields=None):
    body = {"error": {"code": code, "message": message}}
    if fields:
        body["error"]["fields"] = fields
    return jsonify(body), status


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def handle_api_error(err):
        return error_response(err.status, err.code, err.message, err.fields)

    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        code = (err.name or "error").lower().replace(" ", "_")
        return error_response(err.code, code, err.description)

    @app.errorhandler(Exception)
    def handle_unexpected(err):  # pragma: no cover - safety net
        app.logger.exception("Unhandled error")
        return error_response(500, "server_error", "Something went wrong on our side.")
