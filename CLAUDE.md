# aiXhse-daily

Content factory for the Bale bot @aiXhsebot and the site aiXhse.ir: twice-daily verified HSE packages
(morning news card, evening expert reel, Friday quiz) that an n8n workflow broadcasts to every bot user.

- **Scheduled runs: follow `RUNBOOK.md` exactly.** It holds the fact rules, draft schemas and the publish steps.
- Reply to the owner in Persian. Code, file names and JSON keys stay in English.
- Never publish a fact you did not verify in this run against a primary source. Skipping a slot is fine.
- Never name the hosting or AI providers behind the bot/site; never write tokens or API keys into any file
  (this repo is public).
- Media never goes into `main`: `tools/publish.py` force-pushes a rolling orphan `outbox` branch (last 3 days).
  The git proxy refuses tags and branch deletion — do not try them.
- `tools/render_reel.py` is a fork of the hse-reel-maker renderer (branded footer, `brand` end scene).
- Fonts: Vazirmatn (SIL OFL 1.1) in `fonts/`; Noto Sans Old Persian (OFL) for the slogan.
- Brand slogan (owner, 2026-12-27): Ferdowsi line «میاسای ز آموختن یک زمان» written only in Old Persian cuneiform
  (`config/brand.json` -> `slogan`, font `fonts/NotoSansOldPersian-Regular.ttf`). Show it alone, never translated.
- Brand spelling, everywhere in visible text: `aiXhse` (only the X is capital). Write the site as the URL
  `https://aiXhse.ir`, introduced as «☝🏾اولین وب هوشمندِ مهندسی HSE در ایران 🌟» (texts live in `config/brand.json`).
  The repo name `aixhse-daily` and skill names are identifiers and stay as they are.
- Owner's standing requests (2026-12-22): write every card/reel line as a clear full sentence (never cryptic);
  colours follow the content (`palette`), and day/night themes alternate per content type. See RUNBOOK 1.8 and 1b.
