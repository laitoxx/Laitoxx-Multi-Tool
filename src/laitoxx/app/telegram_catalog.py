from __future__ import annotations

from laitoxx.app import telegram_commands
from laitoxx.app.command_model import Command, CommandError, Parameter
from laitoxx.app.command_views import filled


def catalog() -> tuple[Command, ...]:
    account = Parameter("account", "ID of your account from telegram-accounts. The first one is used by default", default="")
    return (
        Command("telegram-accounts", "List your own Telegram accounts saved in Telegram Worker", (),
                telegram_commands.explained(telegram_commands.accounts, CommandError), network=False),
        Command("telegram-profile", "Read a Telegram user, bot, channel, group or invite: ID, data center, all usernames, description, phone if "
                "visible, birthday, registration month, photo dates, linked channel, member count. The owner is not notified and nothing is joined", (
                    Parameter("target", telegram_commands.TARGET, required=True), account,
                ), telegram_commands.explained(telegram_commands.profile, CommandError), report_kind="telegram",
                brief=telegram_commands.profile_view),
        Command("telegram-messages", "Read or search messages of a public Telegram channel or group, optionally only of one author. "
                "Shows active authors and hours. Private conversations are not available", (
                    Parameter("chat", "@username or t.me link of a public channel or group", required=True),
                    Parameter("query", "Words to search for. Empty: the latest messages", default=""),
                    Parameter("author", "Only messages of this user of a group: @username or ID", default=""),
                    Parameter("limit", "Number of messages, up to 500", "integer", default=50), account,
                ), telegram_commands.explained(telegram_commands.messages, CommandError), report_kind="telegram",
                brief=telegram_commands.messages_view),
        Command("telegram-connections", "Find people connected with a Telegram profile through public gifts, pinned stories, links, "
                "common public channels and gift wallets, and links between those people. Reads about one profile per second. Every link has reasons and a strength", (
                    Parameter("target", telegram_commands.TARGET, required=True),
                    Parameter("compare", "Up to 5 more profiles separated by commas: shows the shortest path to each of them", default=""),
                    Parameter("depth", "1: only the profile, 2: also people around it, 3: also people who connect them", "integer", default=2),
                    Parameter("profiles", "Largest number of profiles to read, up to 300", "integer", default=40),
                    Parameter("links", "Also follow links to public channels and groups from descriptions and personal channels: common places, "
                              "links to each other. Reads public pages of t.me", "boolean", default=True),
                    Parameter("transfers", "Also look for TON transfers between wallets of the gifts. Sends the wallet addresses to toncenter.com",
                              "boolean", default=False), account,
                ), telegram_commands.explained(telegram_commands.network, CommandError), report_kind="telegram",
                brief=telegram_commands.connections_view),
        Command("telegram-photos", "Analyze all profile photos of a Telegram user, channel or group: exact time each photo was added (UTC), size, "
                "repeated photos, active hours and days, longest break. The pictures themselves are not returned", (
                    Parameter("target", telegram_commands.TARGET, required=True), account,
                ), telegram_commands.explained(telegram_commands.photos, CommandError), report_kind="telegram", brief=filled),
        Command("telegram-gift", "Read a collectible Telegram gift: current owner, first sender and first owner, date, message, TON wallet", (
                    Parameter("gift", "Link such as https://t.me/nft/PlushPepe-1 or its last part", required=True), account,
                ), telegram_commands.explained(telegram_commands.gift, CommandError), brief=filled),
    )
