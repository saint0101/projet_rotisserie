"""manage.py demo_totp <identifiant> : affiche le code 2FA du moment (développement uniquement).

Permet de se connecter à l'espace gérant de démo sans téléphone. Refusé hors développement (DEMO_COMMANDS_ALLOWED).
"""

import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Affiche le code 2FA courant d'un compte (démo, hors production)."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        if not settings.DEMO_COMMANDS_ALLOWED:
            raise CommandError(
                "demo_totp est réservé au développement : DEMO_COMMANDS_ALLOWED est désactivé."
            )
        device = TOTPDevice.objects.filter(
            user__username=options["username"], confirmed=True
        ).first()
        if device is None:
            raise CommandError("Aucune double authentification active pour ce compte.")
        totp = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift)
        totp.time = time.time()
        remaining = device.step - int(totp.time - device.t0) % device.step
        self.stdout.write(f"{totp.token():0{device.digits}d}  (valable encore {remaining} s)")
