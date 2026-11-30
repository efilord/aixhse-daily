# aixhse-daily

Twice-daily verified HSE content for the Bale bot **@HSEAssistantbot** and **aiXhse.ir**.

| Tehran time | What | Built by |
|---|---|---|
| 08:00 | «خبر روز HSE» — verified news card + 3-line summary | `tools/render_card.py news` |
| 20:00 (Sat–Thu) | 30–40 s expert reel, ISO 3864 colours | `tools/render_reel.py` |
| 20:00 (Fri) | آزمونک جمعه — interactive quiz | `tools/render_card.py quiz` |

Flow: scheduled Claude run → `drafts/<key>.json` → `tools/build_package.py` → `tools/publish.py` (rolling `outbox` branch)
→ n8n previews to the admin 50 min early (with a cancel button) → broadcast to all bot users.

See `RUNBOOK.md` for the fact rules and draft schemas. Fonts: Vazirmatn, SIL Open Font License 1.1 (`fonts/OFL.txt`).
