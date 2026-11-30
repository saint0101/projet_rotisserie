from django.conf import settings
from django.http import HttpRequest


def app_context(request: HttpRequest) -> dict[str, str]:
    return {"ENV_NAME": settings.ENV_NAME}
