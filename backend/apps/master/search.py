"""What each list's one search box matches (D-101, D-103). Matching only, never changes.

A part of the query that normalises to nothing is left out: an empty key would
match every record.
"""

from django.db.models import Exists, OuterRef, Q, QuerySet

from apps.core.text import looks_like_phone, phone_key, search_key, to_latin_digits

from .models import Customer, EngineeringOffice, Plot, PlotOwner, Project


def customers(found: QuerySet[Customer], query: str) -> QuerySet[Customer]:
    """Never ID numbers: a query ends up in server logs (D-103)."""
    match = Q(code__icontains=query)
    if key := search_key(query):
        match |= Q(name_key__contains=key)
    if looks_like_phone(query) and (phone := phone_key(query)):
        match |= Q(mobile_key__contains=phone) | Q(mobile2_key__contains=phone)
    return found.filter(match)


def offices(
    found: QuerySet[EngineeringOffice], query: str
) -> QuerySet[EngineeringOffice]:
    key = search_key(query)
    return found.filter(name_key__contains=key) if key else found.none()


def plots(found: QuerySet[Plot], query: str) -> QuerySet[Plot]:
    match = Q(plan__icontains=to_latin_digits(query))
    if key := search_key(query):
        owners = PlotOwner.objects.filter(plot=OuterRef("pk"), name_key__contains=key)
        # The plot key holds the plan's number and the normalised plot number.
        match |= Q(key__contains=key) | Q(district_key__contains=key)
        match |= Q(Exists(owners))
    return found.filter(match)


def projects(found: QuerySet[Project], query: str) -> QuerySet[Project]:
    match = Q(customer__code__icontains=query)
    if land := to_latin_digits(query).strip():
        match |= Q(land_number__icontains=land)
    if key := search_key(query):
        match |= Q(name_key__contains=key) | Q(customer__name_key__contains=key)
    return found.filter(match)
