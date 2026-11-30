from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Utilisateur nominatif (ENF-08).

    Défini dès la phase 0 pour que AUTH_USER_MODEL soit en place avant la
    première migration. Rôle, PIN haché et 2FA arrivent en phases 1 et 2.
    """

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"
