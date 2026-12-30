from __future__ import annotations

from telethon import errors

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
