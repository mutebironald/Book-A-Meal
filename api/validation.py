"""Small, dependency-free request validation helpers."""
import re

from flask import request

from .errors import APIError, ValidationError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise APIError(400, "Send a JSON object in the request body.")
    return data


class Validator:
    """Collects field errors so the client can show all of them at once."""

    def __init__(self, data):
        self.data = data
        self.errors = {}
        self.clean = {}

    def string(self, field, *, required=True, min_len=1, max_len=255, default=None):
        value = self.data.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            if required:
                self.errors[field] = "This field is required."
            elif default is not None:
                self.clean[field] = default
            return self
        if not isinstance(value, str):
            self.errors[field] = "Must be text."
            return self
        value = value.strip()
        if len(value) < min_len:
            self.errors[field] = f"Must be at least {min_len} characters."
        elif len(value) > max_len:
            self.errors[field] = f"Must be at most {max_len} characters."
        else:
            self.clean[field] = value
        return self

    def email(self, field="email"):
        self.string(field, max_len=254)
        if field in self.clean:
            value = self.clean[field].lower()
            if not EMAIL_RE.match(value):
                self.errors[field] = "Enter a valid email address."
                del self.clean[field]
            else:
                self.clean[field] = value
        return self

    def password(self, field="password"):
        value = self.data.get(field)
        if not isinstance(value, str) or not value:
            self.errors[field] = "This field is required."
        elif len(value) < 8:
            self.errors[field] = "Must be at least 8 characters."
        elif len(value) > 128:
            self.errors[field] = "Must be at most 128 characters."
        elif not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
            self.errors[field] = "Must contain at least one letter and one number."
        else:
            self.clean[field] = value
        return self

    def integer(self, field, *, required=True, minimum=None, maximum=None):
        value = self.data.get(field)
        if value is None or value == "":
            if required:
                self.errors[field] = "This field is required."
            return self
        if isinstance(value, bool):
            self.errors[field] = "Must be a whole number."
            return self
        try:
            number = int(value)
            if isinstance(value, float) and not value.is_integer():
                raise ValueError
        except (TypeError, ValueError):
            self.errors[field] = "Must be a whole number."
            return self
        if minimum is not None and number < minimum:
            self.errors[field] = f"Must be at least {minimum}."
        elif maximum is not None and number > maximum:
            self.errors[field] = f"Must be at most {maximum}."
        else:
            self.clean[field] = number
        return self

    def choice(self, field, choices, *, required=True, default=None):
        value = self.data.get(field, default)
        if value is None:
            if required:
                self.errors[field] = "This field is required."
            return self
        if value not in choices:
            self.errors[field] = f"Must be one of: {', '.join(choices)}."
        else:
            self.clean[field] = value
        return self

    def url(self, field, *, required=False):
        self.string(field, required=required, max_len=500)
        if field in self.clean and not re.match(r"^https?://", self.clean[field]):
            self.errors[field] = "Must start with http:// or https://."
            del self.clean[field]
        return self

    def done(self):
        if self.errors:
            raise ValidationError(self.errors)
        return self.clean
