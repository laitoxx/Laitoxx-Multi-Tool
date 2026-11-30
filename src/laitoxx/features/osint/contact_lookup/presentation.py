from laitoxx.core.localization.i18n import translator


def status_text(status):
    return translator.get("contact_status_" + status)


def reason_text(reason):
    if reason.startswith("http_"):
        return translator.get("contact_reason_http", code=reason[5:])
    key = "contact_reason_" + reason
    value = translator.get(key)
    return value if value != key else translator.get("contact_reason_unrecognized_response")
