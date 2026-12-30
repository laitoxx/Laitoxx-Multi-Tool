from __future__ import annotations

import asyncio

from telethon import errors

from .errors import TelegramError

CODES = (
    ((errors.AuthKeyUnregisteredError, errors.SessionRevokedError, errors.SessionExpiredError, errors.AuthKeyDuplicatedError), "session_dead"),
    ((errors.UserDeactivatedError, errors.UserDeactivatedBanError, errors.PhoneNumberBannedError), "banned"),
    ((errors.ApiIdInvalidError,), "api_keys"),
    ((errors.PhoneNumberInvalidError,), "phone"),
    ((errors.PhoneNumberUnoccupiedError,), "phone_unregistered"),
    ((errors.PhoneCodeInvalidError, errors.PhoneCodeEmptyError, errors.PhoneCodeExpiredError), "code"),
    ((errors.PasswordHashInvalidError,), "cloud_password"),
    ((errors.PhoneNotOccupiedError,), "phone_hidden"),
    ((errors.UsernameNotOccupiedError, errors.UsernameInvalidError), "not_found"),
    ((errors.InviteHashExpiredError, errors.InviteHashInvalidError), "invite"),
    ((errors.ChannelPrivateError, errors.ChatAdminRequiredError), "closed"),
)


def translate(error: Exception) -> Exception:
    if isinstance(error, errors.FloodError) and getattr(error, "seconds", None):
        return TelegramError("flood", seconds=error.seconds)
    code = next((code for kinds, code in CODES if isinstance(error, kinds)), None)
    if code:
        return TelegramError(code)
    if isinstance(error, errors.RPCError):
        return TelegramError("answer", detail=str(error)[:300])
    return TelegramError("network") if isinstance(error, (OSError, asyncio.TimeoutError)) else error
