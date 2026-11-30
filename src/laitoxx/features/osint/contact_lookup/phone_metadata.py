from datetime import UTC, datetime

from .catalog import normalize_query


def describe_phone(value, language="en"):
    import phonenumbers
    from babel import Locale
    from babel.core import get_global
    from babel.numbers import get_currency_name, get_territory_currencies
    from phonenumbers import carrier, geocoder, timezone

    query = normalize_query(value, "phone")
    try:
        number = phonenumbers.parse(query, None)
    except phonenumbers.NumberParseException:
        return {
            "query": query, "international": query, "country_code": "", "country": "", "country_en": "",
            "calling_code": "", "valid": False, "possible": False, "area": "", "area_en": "",
            "region": "", "city": "", "number_type": "other", "carrier": "", "currencies": [],
            "timezones": [], "location_basis": "numbering_plan", "layers": [], "weather": {}, "issues": [],
            "checked_at": datetime.now(UTC).isoformat(), "language": language,
            "metadata_source": "libphonenumber " + phonenumbers.__version__ + " / CLDR",
        }
    valid = phonenumbers.is_valid_number(number)
    country_code = phonenumbers.region_code_for_number(number) or ""
    if country_code == "001":
        country_code = ""
    locale = Locale.parse(language if language in {"ru", "en", "uk", "tr"} else "en")
    country = str(locale.territories.get(country_code, ""))
    country_en = str(Locale.parse("en").territories.get(country_code, ""))
    area = geocoder.description_for_number(number, language) if valid else ""
    area_en = geocoder.description_for_number(number, "en") if valid else ""
    if area in {country, country_en}:
        area = ""
    if area_en == country_en:
        area_en = ""
    currencies = get_territory_currencies(country_code) if country_code else []
    zones = [zone for zone in timezone.time_zones_for_number(number) if zone != "Etc/Unknown"] if valid else []
    territories, aliases = get_global("zone_territories"), get_global("zone_aliases")
    country_zones = [zone for zone in zones if territories.get(aliases.get(zone, zone)) == country_code]
    zones = country_zones or zones
    names = {0: "fixed_line", 1: "mobile", 2: "fixed_or_mobile", 3: "toll_free", 4: "premium", 6: "voip"}
    return {
        "query": query, "international": phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
        "country_code": country_code, "country": country, "country_en": country_en,
        "calling_code": str(number.country_code), "valid": valid,
        "possible": phonenumbers.is_possible_number(number), "area": area, "area_en": area_en,
        "region": "", "city": "", "number_type": names.get(phonenumbers.number_type(number), "other"),
        "carrier": carrier.name_for_number(number, language) if valid else "",
        "currencies": [{"code": code, "name": get_currency_name(code, locale=locale)} for code in currencies],
        "timezones": zones, "location_basis": "numbering_plan", "layers": [], "weather": {}, "issues": [],
        "checked_at": datetime.now(UTC).isoformat(), "language": language,
        "metadata_source": "libphonenumber " + phonenumbers.__version__ + " / CLDR",
    }
