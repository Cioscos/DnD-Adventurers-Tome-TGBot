# SRD 5e catalogue (English source)

Generated data from the D&D 5e System Reference Document 2014, fetched from
https://www.dnd5eapi.co. Content is licensed CC-BY-4.0 (Wizards of the Coast SRD 5.1).
Italian translations are added next to each `en` field by a later step.

Regenerate (from Windows): `uv run python scripts/build_srd_catalog.py`

`monsters-2024.json` comes from the SRD 5.2 (`/api/2024`), picked by 2024 characters (D-057):
`uv run python scripts/build_srd_catalog.py monsters-2024` (keeps its Italian; the rest via
`scripts/srd_translation_batches.py`, kind `monsters-2024`).

Do not edit the JSON by hand; curated magic-item mechanics and racial roll notes
live in the script (`MECHANICS`, `ROLL_NOTES`).
