"""Vues des comptes : connexion (PIN, gérant + 2FA), PIN personnel, poste, utilisateurs."""

import base64
import io
from typing import Any, cast

import qrcode
import qrcode.image.svg
from axes.models import AccessAttempt
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.audit.models import AuditAction
from apps.audit.services import record

from . import services
from .forms import ManagerLoginForm, NewPinForm, OtpForm, PinLoginForm, UserForm, WorkstationForm
from .middleware import WORKSTATION_COOKIE, workstation_of
from .models import Role, User
from .permissions import ROLE_HOME, matrix_rows, needs_otp, permission_required

OTP_BLOCKED_MESSAGE = "Trop de codes 2FA incorrects : réessayez dans 15 minutes."
# Après la 2FA, le gérant revient sur l'enregistrement du terminal s'il l'avait demandé.
AFTER_OTP_KEY = "tr_after_otp"


def current_user(request: HttpRequest) -> User:
    """Utilisateur d'une vue protégée (connexion déjà vérifiée)."""
    return cast(User, request.user)


def home_url(user: User) -> str:
    if needs_otp(user):
        return reverse("accounts:otp_verify")
    return (
        reverse(ROLE_HOME.get(Role(user.role), "accounts:login"))
        if user.role
        else reverse("accounts:login")
    )


# ------------------------------------------------------------- connexion PIN
def login_picker(request: HttpRequest) -> HttpResponse:
    """Écran 1 de la maquette : « Qui êtes-vous ? » (comptes de l'équipe, hors gérant)."""
    if request.user.is_authenticated:
        return redirect(home_url(current_user(request)))
    if workstation_of(request) is None:
        # Terminal inconnu (navigateur quelconque sur Internet) : ni liste de l'équipe, ni PIN.
        return render(request, "accounts/terminal_unregistered.html", status=403)
    users = (
        User.objects.filter(is_active=True)
        .exclude(role=Role.GERANT)
        .exclude(role="")
        .order_by("role", "first_name")
    )
    locked = services.locked_usernames()
    return render(request, "accounts/login_picker.html", {"users": users, "locked": locked})


def pin_login(request: HttpRequest, username: str) -> HttpResponse:
    if workstation_of(request) is None:
        return redirect("accounts:login")
    user = get_object_or_404(User, username=username, is_active=True)
    if user.role == Role.GERANT:
        return redirect("accounts:manager_login")
    if services.is_locked(user.username):
        return render(request, "accounts/locked.html", {"person": user}, status=403)

    form = PinLoginForm(request.POST or None)
    error = ""
    if request.method == "POST" and form.is_valid():
        authenticated = authenticate(request, username=user.username, pin=form.cleaned_data["pin"])
        if authenticated is not None:
            login(request, authenticated, backend="apps.accounts.backends.PinBackend")
            if authenticated.must_change_pin:
                return redirect("accounts:change_pin")
            return redirect(home_url(authenticated))
        if user.temporary_pin_expired:
            error = "Ce code provisoire a expiré (24 h). Demandez un nouveau code au gérant."
        else:
            remaining = settings.AXES_FAILURE_LIMIT - _failures(user.username)
            error = f"Code incorrect. Encore {remaining} essai{'s' if remaining > 1 else ''} avant le verrouillage."
    elif request.method == "POST":
        error = "Saisissez votre code à 4 chiffres."
    return render(request, "accounts/pin.html", {"person": user, "form": form, "error": error})


def _failures(username: str) -> int:
    attempt = AccessAttempt.objects.filter(username=username).first()
    return attempt.failures_since_start if attempt else 0


def locked_out(
    request: HttpRequest, response: HttpResponse | None = None, credentials: Any = None
) -> HttpResponse:
    """Réponse d'axes après 5 échecs (AXES_LOCKOUT_CALLABLE)."""
    username = (credentials or {}).get("username", "") if isinstance(credentials, dict) else ""
    person = User.objects.filter(username=username).first()
    return render(request, "accounts/locked.html", {"person": person}, status=403)


@login_required
def change_pin(request: HttpRequest) -> HttpResponse:
    user = current_user(request)
    form = NewPinForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.change_own_pin(user, form.cleaned_data["pin"], request=request)
        except services.PinError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, "Votre code personnel est enregistré.")
            return redirect(home_url(user))
    return render(
        request, "accounts/change_pin.html", {"form": form, "temporary": user.must_change_pin}
    )


# -------------------------------------------------- connexion du gérant + 2FA
def manager_login(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated and not needs_otp(request.user):
        return redirect(home_url(current_user(request)))
    form = ManagerLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = authenticate(
            request, username=form.cleaned_data["username"], password=form.cleaned_data["password"]
        )
        if user is not None and services.otp_blocked(user):
            form.add_error(None, OTP_BLOCKED_MESSAGE)
        elif user is not None and (user.role == Role.GERANT or user.is_superuser):
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            has_device = TOTPDevice.objects.filter(user=user, confirmed=True).exists()
            return redirect("accounts:otp_verify" if has_device else "accounts:otp_setup")
        else:
            form.add_error(
                None,
                "Identifiant ou mot de passe incorrect."
                if user is None
                else "Ce compte se connecte avec son code, depuis l'écran de l'équipe.",
            )
    return render(request, "accounts/manager_login.html", {"form": form})


def _otp_failed(request: HttpRequest) -> HttpResponse | None:
    """Code 2FA faux. Le compteur est tenu par compte (et non par session) : se reconnecter
    avec le mot de passe ne donne pas de nouveaux essais."""
    user = current_user(request)
    if not services.otp_failed(user):
        return None
    logout(request)
    record(
        None,
        AuditAction.LOGIN_LOCKOUT,
        user,
        reason=f"{services.MAX_SECRET_FAILURES} codes 2FA incorrects : connexion bloquée 15 min",
        request=request,
    )
    messages.error(request, OTP_BLOCKED_MESSAGE)
    return redirect("accounts:manager_login")


def _otp_passed(request: HttpRequest, device: TOTPDevice) -> HttpResponse:
    user = current_user(request)
    otp_login(request, device)
    services.otp_succeeded(user)
    if request.session.pop(AFTER_OTP_KEY, None) == "workstation":
        return redirect("accounts:workstation")
    return redirect(home_url(user))


def _otp_guard(request: HttpRequest) -> HttpResponse | None:
    """Session ouverte avant un blocage (autre onglet) : elle ne sert pas à continuer d'essayer."""
    if services.otp_blocked(request.user):
        logout(request)
        messages.error(request, OTP_BLOCKED_MESSAGE)
        return redirect("accounts:manager_login")
    return None


@login_required
def otp_verify(request: HttpRequest) -> HttpResponse:
    if not needs_otp(request.user):
        return redirect(home_url(current_user(request)))
    device = TOTPDevice.objects.filter(user=request.user, confirmed=True).first()
    if device is None:
        return redirect("accounts:otp_setup")
    if (response := _otp_guard(request)) is not None:
        return response
    form = OtpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if device.verify_token(form.cleaned_data["token"]):
            return _otp_passed(request, device)
        form.add_error("token", "Code invalide ou expiré.")
        if (response := _otp_failed(request)) is not None:
            return response
    return render(request, "accounts/otp_verify.html", {"form": form})


@login_required
def otp_setup(request: HttpRequest) -> HttpResponse:
    """1re connexion du gérant : il scanne le QR code puis confirme avec un code (T-08)."""
    user = current_user(request)
    if user.role != Role.GERANT and not user.is_superuser:
        return redirect(home_url(user))
    if TOTPDevice.objects.filter(user=user, confirmed=True).exists():
        return redirect("accounts:otp_verify")
    if (response := _otp_guard(request)) is not None:
        return response
    device, _ = TOTPDevice.objects.get_or_create(
        user=user, confirmed=False, defaults={"name": "Application d'authentification"}
    )
    form = OtpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if device.verify_token(form.cleaned_data["token"]):
            device.confirmed = True
            device.save(update_fields=["confirmed"])
            record(
                user,
                AuditAction.USER_CHANGE,
                user,
                reason="Double authentification activée",
                request=request,
            )
            messages.success(request, "Double authentification activée.")
            return _otp_passed(request, device)
        form.add_error("token", "Code invalide. Vérifiez l'heure du téléphone puis réessayez.")
        if (response := _otp_failed(request)) is not None:
            return response
    image = qrcode.make(device.config_url, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buffer = io.BytesIO()
    image.save(buffer)
    qr_data_uri = "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode()
    secret = device.config_url.split("secret=")[1].split("&")[0]
    return render(
        request,
        "accounts/otp_setup.html",
        {"form": form, "qr_data_uri": qr_data_uri, "secret": secret},
    )


@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    logout(request)
    return redirect("accounts:login")


# --------------------------------------------------------------- poste
def choose_workstation(request: HttpRequest) -> HttpResponse:
    """Enregistre ce terminal comme poste de travail : réservé au gérant (2FA validée).

    Seuls les terminaux enregistrés affichent l'équipe et acceptent les PIN : depuis un
    navigateur quelconque, personne ne peut deviner un PIN ni verrouiller les comptes.
    """
    if not request.user.is_authenticated or needs_otp(request.user):
        request.session[AFTER_OTP_KEY] = "workstation"
    if not request.user.is_authenticated:
        messages.info(request, "Connectez-vous comme gérant pour enregistrer ce terminal.")
        return redirect("accounts:manager_login")
    return _register_workstation(request)


@permission_required("users.manage")
def _register_workstation(request: HttpRequest) -> HttpResponse:
    form = WorkstationForm(
        request.POST or None, initial={"workstation": getattr(request, "workstation", None)}
    )
    if request.method == "POST" and form.is_valid():
        workstation = form.cleaned_data["workstation"]
        record(
            current_user(request),
            AuditAction.SETTINGS_CHANGE,
            workstation,
            reason="Terminal enregistré",
            request=request,
        )
        # Le terminal sert ensuite à l'équipe : le gérant n'y reste pas connecté.
        logout(request)
        response = redirect("accounts:login")
        response.set_signed_cookie(
            WORKSTATION_COOKIE,
            workstation.pk,
            salt="poste",
            max_age=365 * 24 * 3600,
            httponly=True,
            samesite="Lax",
            secure=request.is_secure(),
        )
        messages.success(
            request,
            f"Ce terminal est enregistré comme poste « {workstation} ». Le gérant est déconnecté.",
        )
        return response
    return render(request, "accounts/workstation.html", {"form": form})


# ------------------------------------------------------------ utilisateurs
@permission_required("users.manage")
def user_list(request: HttpRequest) -> HttpResponse:
    users = User.objects.exclude(role="").order_by("-is_active", "role", "first_name")
    roles = [Role.GERANT, Role.OPERATEUR, Role.CUISINE, Role.LIVREUR]
    return render(
        request,
        "accounts/user_list.html",
        {
            "users": users,
            "locked": services.locked_usernames(),
            "matrix": matrix_rows(),
            "roles": [r.label for r in roles],
            "nav_active": "utilisateurs",
        },
    )


@permission_required("users.manage")
def user_create(request: HttpRequest) -> HttpResponse:
    form = UserForm(request.POST or None, initial={"role": Role.OPERATEUR})
    if request.method == "POST" and form.is_valid():
        user, secret = services.create_user(
            current_user(request), form.cleaned_data, request=request
        )
        return render(
            request,
            "accounts/user_secret.html",
            {"person": user, "secret": secret, "nav_active": "utilisateurs"},
        )
    return render(request, "accounts/user_form.html", {"form": form, "nav_active": "utilisateurs"})


@permission_required("users.manage")
def user_edit(request: HttpRequest, pk: int) -> HttpResponse:
    person = get_object_or_404(User, pk=pk)
    form = UserForm(request.POST or None, instance=person)
    if request.method == "POST" and form.is_valid():
        services.update_user(
            current_user(request), User.objects.get(pk=pk), form.cleaned_data, request=request
        )
        messages.success(request, f"Compte de {person.get_full_name()} enregistré.")
        return redirect("accounts:user_list")
    return render(
        request,
        "accounts/user_form.html",
        {"form": form, "person": person, "nav_active": "utilisateurs"},
    )


@require_POST
@permission_required("users.manage")
def user_reset_pin(request: HttpRequest, pk: int) -> HttpResponse:
    person = get_object_or_404(User, pk=pk)
    try:
        pin = services.reset_pin(current_user(request), person, request=request)
    except services.PinError as exc:
        messages.error(request, str(exc))
        return redirect("accounts:user_list")
    return render(
        request,
        "accounts/user_secret.html",
        {"person": person, "secret": pin, "nav_active": "utilisateurs"},
    )


@require_POST
@permission_required("users.manage")
def user_unlock(request: HttpRequest, pk: int) -> HttpResponse:
    person = get_object_or_404(User, pk=pk)
    services.unlock(current_user(request), person, request=request)
    messages.success(request, f"Compte de {person.get_full_name()} déverrouillé.")
    return redirect("accounts:user_list")


@require_POST
@permission_required("users.manage")
def user_toggle_active(request: HttpRequest, pk: int) -> HttpResponse:
    person = get_object_or_404(User, pk=pk)
    try:
        services.set_active(current_user(request), person, not person.is_active, request=request)
    except PermissionError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            f"Compte de {person.get_full_name()} {'réactivé' if person.is_active else 'désactivé'}.",
        )
    return redirect("accounts:user_list")
