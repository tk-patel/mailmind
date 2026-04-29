# Changelog

All notable MailMind-facing changes recorded here. Entries use [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) style (Added / Changed / Fixed) and approximate dates Newest-first.

---


## 2026-04-29

### Changed

- **`mailmind fetch`**: Gmail message IDs returned by **`users.messages.list`** are checked against **`emails.provider_id`** before calling **`messages.get`**. Mail already synced is **skipped**, saving quota and speeding repeat runs when combined with **`--limit` / `-n`**, which now caps **new** inserts (MailMind keeps paging the Gmail listing until enough unseen messages are found or the query is exhausted).

### Added

- **`CHANGELOG.md`**: Repo-level changelog for CLI and service-visible behavior.

### Fixed

- **`mailmind fetch`**: Abort with a clear message (exit **`1`**) while a classify job is **`pending`** or **`running`**, avoiding SQLite **`database is locked`** when overlapping fetch with **`mailmind classify`** (including the background worker).

### Notes

- Fetch still **inserts-only** locally; it **does not** refresh rows for previously imported messages.
