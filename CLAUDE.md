# aiXhse-daily

Content factory for the Bale bot @HSEAssistantbot and the site aiXhse.ir: twice-daily verified HSE packages
(morning news card, evening expert reel, Friday quiz) that an n8n workflow broadcasts to every bot user.

- **Scheduled runs: follow `RUNBOOK.md` exactly.** It holds the fact rules, draft schemas and the publish steps.
- Reply to the owner in Persian. Code, file names and JSON keys stay in English.
- Never publish a fact you did not verify in this run against a primary source. Skipping a slot is fine.
- Never name the hosting or AI providers behind the bot/site; never write tokens or API keys into any file
  (this repo is public).
- Media never goes into `main`: packages are pushed as orphan tags `p-<key>` by `tools/publish.py`.
- `tools/render_reel.py` is a fork of the hse-reel-maker renderer (branded footer, `brand` end scene).
- Fonts: Vazirmatn (SIL OFL 1.1) in `fonts/`.
