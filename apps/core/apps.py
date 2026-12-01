import mimetypes

from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = "Socle"

    def ready(self) -> None:
        # Les images Docker « slim » n'ont pas /etc/mime.types : sans ces types, les photos WebP
        # partent en application/octet-stream et le navigateur les bloque (en-tête nosniff).
        mimetypes.add_type("image/webp", ".webp")
        mimetypes.add_type("application/manifest+json", ".webmanifest")
