"""Application errors translated into the public JSON error contract."""


class CampusPulseError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class RecordNotFound(CampusPulseError):
    def __init__(self, resource: str = "record") -> None:
        super().__init__("not_found", f"{resource} was not found.", status_code=404)


class ServiceUnavailable(CampusPulseError):
    def __init__(self, service: str = "requested service") -> None:
        super().__init__("service_unavailable", f"{service} is temporarily unavailable.", status_code=503)
