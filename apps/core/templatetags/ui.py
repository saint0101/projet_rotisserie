"""Balises de template de l'interface : icônes, montants, matrice de droits."""

from django import template
from django.templatetags.static import static
from django.utils.html import format_html

from apps.core.utils import format_fcfa

register = template.Library()


@register.simple_tag
def icon(name: str, css: str = "") -> str:
    """{% icon "phone" %} → icône du sprite Lucide de la charte (décorative, aria-hidden)."""
    return format_html(
        '<svg class="icon {}" aria-hidden="true" focusable="false"><use href="{}#{}"></use></svg>',
        css,
        static("icons/sprite.svg"),
        name,
    )


@register.filter
def fcfa(amount: int | str | None) -> str:
    """{{ order.total|fcfa }} → « 12 500 F CFA » (vide si le montant est absent)."""
    if amount is None or amount == "":
        return ""
    return format_fcfa(int(amount))


@register.simple_tag(takes_context=True)
def can(context: template.Context, code: str) -> bool:
    """{% can "settings.manage" as ok %} : consulte la matrice de droits."""
    from apps.accounts.permissions import has_perm

    request = context.get("request")
    return bool(request and has_perm(request.user, code))


@register.filter
def kv(data: object) -> str:
    """Dict JSON du journal d'audit → « clé : valeur » sur plusieurs lignes."""
    if not isinstance(data, dict) or not data:
        return ""
    return "\n".join(f"{k} : {'—' if v in (None, '') else v}" for k, v in data.items())


@register.filter
def phone(number: str | None) -> str:
    """0707123456 → « 07 07 12 34 56 »."""
    if not number or len(number) != 10:
        return number or ""
    return " ".join(number[i : i + 2] for i in range(0, 10, 2))
