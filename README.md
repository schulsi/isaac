<p align="center">
  <img src="frontend/public/icons/icon.svg" alt="Isaac" width="80">
</p>

<h1 align="center">Isaac</h1>
<h3 align="center">Farm & Homestead Assistant</h3>

> **About this fork** — This independent fork of [n0mad1k/isaac](https://github.com/n0mad1k/isaac) adapts Isaac for gardening in Germany, from sowing indoors to planting outside. It adds local weather warnings, metric units, euro displays and ntfy reminders.

<p align="center">
  <em>"Isaac planted crops in that land and the same year reaped a hundredfold, because the LORD blessed him." — Genesis 26:12</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-Commons%20Clause-blue" alt="License">
  <img src="https://img.shields.io/badge/python-3.15-green" alt="Python">
  <img src="https://img.shields.io/badge/react-19-blue" alt="React">
  <img src="https://img.shields.io/badge/platform-Raspberry%20Pi-red" alt="Platform">
</p>

<p align="center">
A self-hosted farm and homestead management system that runs on a Raspberry Pi.<br>
Track your plants, animals, equipment, finances, and more — all from a beautiful, touch-friendly interface.
</p>

---

## What changed in this fork

- **[Germany](docker/README.md#germany)** — Get DWD municipal warnings and DWD ICON forecasts without a personal weather station. The interface displays metric units and euros. Existing amounts keep their numeric value.
- **[Seed batches](#from-indoor-starts-to-harvest)** — Track germination, potting up, hardening off and transplanting. Record each step when it happens.
- **[Plant care](#planting-and-care-reminders)** — Schedule sowing, watering, feeding and harvest checks. Outdoor watering reminders can skip a check after enough rain.
- **[ntfy](#ntfy-push-notifications)** — Choose push, email or both by category. Test delivery in Settings and see overdue tasks separately in the daily summary.
- **[Maintenance](docs/ci-renovate.md)** — GitHub Actions checks the backend, frontend and Docker Compose deployment. Renovate proposes dependency updates.

See the [changelog](CHANGELOG.md) for the full fork summary and [backend recovery notes](backend/RESTORATION.md) for compatibility limits. Screenshots below come from the upstream wiki and may differ from this fork.

## At a Glance

![Dashboard](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/dashboard.png)

Isaac gives you a single dashboard to manage your entire homestead. Weather forecasts and optional station readings, today's tasks and schedule, frost protection alerts, feeding schedules, sun/moon data, and budget overview — all updating in real time.

**Dashboard widgets include:**
- Local forecasts, weather warnings and optional station readings
- Today's schedule with time and location badges
- Sun/moon rise and set times with civil twilight
- Animal feeding schedule
- Frost and cold protection alerts
- Budget ticker
- Daily Bible verse (optional)
- Storage health monitoring

---

## What You Can Do

### Manage Your Garden

Plan, plant, and track everything that grows on your property.

![Garden Overview](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/garden-overview.png)

- **Plant tracking** with watering, fertilizing, pruning, and harvesting schedules
- **Growth stage tracking** — seed, seedling, transplanted, vegetative, flowering, fruiting, harvesting, dormant
- **Photo documentation** — upload multiple photos per plant
- **Care logs** — record every watering, feeding, pruning, and harvest
- **Auto-generated reminders** — Isaac creates tasks from your care schedules automatically
- **Auto-watering logic** — skips watering tasks when rain is detected

![Seed Catalog](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/garden-seeds.png)

- **Seed catalog** with planting depth, spacing, germination time, and days to maturity
- **Seed inventory** tracking with supplier and source info

- **Garden planner** with frost date awareness and month-by-month planting view
- **Growing season progress** indicator based on your first and last frost dates
- **Succession planting** support with configurable intervals
- **Garden bed designer** — raised beds, in-ground, containers, rows, and greenhouses
- **Plant placement** within beds with dimensions
- **Companion planting** reference chart — see which plants grow well together and which to keep apart
- **Garden journal** — log observations over time with photos and notes
- **Plant data** — Import a PFAF URL or [look up plants and seeds on Permapeople](#permapeople-lookup).

#### From indoor starts to harvest

Open **Garden → Batches → New batch** and select a seed. To track an existing
indoor start, choose **Track batch** in Planner. Review the proposed germination
and maturity intervals, frost date, target planting date and care times.
For a maturity range, the first number is the initial estimate. Choose whether
to count maturity from sowing or transplanting.

Confirm sowing, germination, pricking out, indoor growth, hardening, outdoor
planting and harvesting as they happen. Each confirmation updates the linked
plant and creates a journal entry. You can adjust the count, location and
care intervals at the relevant step. Suggestions repeat until confirmed.
Morning and evening checks during hardening use the local DWD ICON forecast
when available. Frost dates and forecasts are guidance, and Isaac never
moves a batch automatically.

The nursery calendar shows sowing, germination, indoor growth, hardening
and outdoor growth through first harvest. Use the year arrows to compare
batches. Peak indoor demand counts overlapping batches at each location,
assuming one place per plant. Confirmations update the estimates.

In **Layout**, click a free cell or **Add Plant**, then **From indoor batch**.
Select an unreserved indoor batch, confirm its outdoor date and choose how
many places to reserve. A clicked cell gets the first plant. Isaac assigns
the rest to free cells and opens the plan on the outdoor date.

You can also choose **Reserve outdoor space** when creating or editing a batch. You can
reserve fewer places than you sow. In **Layout**, select **Show** beside the
reservation and move the blue cells to plan the exact positions. At transplanting,
confirm the bed and count. Isaac reuses reserved cells in the same bed first,
releasing surplus cells and filling any additional places from available space.
Only the transplanted count continues in the batch. Use separate batches
for plants going to different beds. Rain skipping becomes available outdoors.
Record additional harvests with notes. **Finish batch** stops reminders,
releases the cells and archives the linked plant while preserving the journal
and history.

#### Plan beds through the seasons

Open **Garden → Layout → New Bed**. Enter bed dimensions and separate row
and plant spacings in centimetres. The overview uses a 50 cm grid. Drag
beds into place or edit their offsets. Existing beds may initially overlap.
The detail grid uses larger tap targets and shows one place per cell.

- Select **Row** as the bed type or enable **Plant in rows** on another bed. Choose **Row direction** to run numbered rows across the width (default) or along the length. Changing direction keeps each plant’s row number and position within that row. Move any placements that would end up outside the new grid before changing direction. The grid defines possible positions. Striped cells show spacing buffers on the selected day.
- Automatic reservations and transplanting use the larger minimum plant spacing of each pair. In row mode, separate rows must also honour both crops’ row spacing. Use explicit units such as `30 cm` or `12 inches`. Ranges use the lower bound. Missing or unreadable values fall back to the grid.
- Capacity reflects automatic placement starting with the selected cell and filling in row order. A different starting cell can change the result. Manual moves can override spacing warnings. Resolve any conflicts before confirming a transplant.
- Choose a month to see the crops planned for that month. Set the exact date to inspect a succession. Monthly counts include each cell used at any point in that month once.
- Choose an empty cell, a crop and a planting date. **Suggest a spot** ranks available cells using spacing, nearby companion plants and the previous year's crop family where known. Amber warnings are advisory. The local companion chart and name mappings cover a limited set of crops.
- Drag a crop inside the bed, or tap it and then a free cell. The server checks the entire planned interval. Dates are inclusive. A second crop can start the day after the last day in bed.
- The last day in bed is independent of the first harvest. Leave it empty for ongoing use. For ordinary plantings it ends reminders. For indoor batches it ends the space reservation only. Confirm **Finish batch** to end care.
- Keep completed plantings with an end date for rotation history. Removing an ordinary planting deletes it from the plan.

#### Planting and care reminders

In **Garden → Planner → Add Planting** or **Garden → Layout → Add Plant**,
choose a date and turn on **Planting & care reminders**. Set the planting
time, care time and intervals in days. The first watering and fertilizer
checks occur one full interval after the planting date. An optional harvest
check ends recurring care on that date. Edit the planting to extend it.
Marking the planting complete leaves care active. Removing it or turning
off reminders stops future messages.

Under **Settings → Notification Categories → Plant Care Tasks**, enable
ntfy, email or both. Each planting can use all enabled channels or just one.
The reminders go directly to the shared destinations. A separate calendar
task is unnecessary. The backend checks every minute in the configured time
zone and catches up for 15 minutes. Existing plantings keep reminders off.

For outdoor crops you can skip a water check after a set rainfall in mm.
Isaac uses station readings since the previous scheduled check, or the
DWD ICON estimate for the current day when no readings are available.
Missing rainfall data keeps the check active.

**Frost protection:**
- Isaac watches the weather forecast and tells you which plants to cover tonight
- Automated frost protection alert emails sent before temperatures drop
- Per-plant frost sensitivity tracking

---

### Track Your Animals

From the family dog to the whole herd.

![All Animals](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/animals-all.png)

- **Pets and livestock** with health records, feeding schedules, and expense tracking
- **Animal profiles** — breed, birth date, weight, gender, location, photos, and notes
- **Tags and labels** — Sick, Injured, Pregnant, Nursing, Quarantine, For Sale, Special Diet, Senior, and more
- **Care schedules** for worming, vaccinations, hoof trims, dental, vet visits, and custom care types
- **Care logs** — record every treatment, medication, and vet visit
- **Feeding schedules** — feed type, frequency, quantity, and reminders
- **Expense tracking** — vet, medication, feed, supplies, processing costs with receipt uploads
- **Cold weather alerts** — Isaac checks the forecast and tells you which animals need blankets
- **Livestock production** — processing records with weights and cost-per-pound calculations
- **Automatic reminders** grouped by care type ("Worming: 3 animals due")
- **Export** animal data and expense reports

---

### Stay On Top of Tasks

Never forget a chore, appointment, or maintenance item again.

![To Do Today](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/todo-today.png)

- **8 task views**: Today, Upcoming, This Week, This Month, All, Backlog, Overdue, and Metrics
- **Completion metrics** — track your productivity streaks and completion rates

![Calendar Week](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/calendar-week.png)

- **Calendar** with day, week, and month views — auto-scrolls to current hour
- **Recurring tasks** — daily, weekly, monthly, or any custom interval with day-of-week selection
- **CalDAV sync** — bi-directional sync with iPhone and Android calendars
- **Weather-dependent tasks** — automatically skip when conditions are bad (rain, extreme temps)
- **Task linking** — attach tasks to animals, plants, vehicles, equipment, farm areas, or team members
- **Task alerts** — reminders at 15min, 30min, 1hr, or 2hr before due time
- **Backlog** — unscheduled tasks you can pull into today's schedule when ready
- **Auto-generated reminders** — Isaac creates tasks from plant care schedules, animal care schedules, vehicle maintenance, equipment maintenance, home maintenance, and farm area maintenance

---

### Track Maintenance

Vehicles, equipment, your house, and farm infrastructure.

![Vehicles](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/vehicles.png)

- **Vehicles** — oil changes by mileage, inspections by date, tractor service by hours
- **Service records** with date, mileage, cost, parts used, service provider, and photos

![Equipment](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/equipment.png)

- **Equipment** — maintenance schedules for every tool and implement, tracked by date or usage hours

![Home Maintenance](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/home-maintenance.png)

- **Home** — HVAC filters, gutters, smoke detectors, septic, roof, plumbing, appliances, and everything else

![Farm Areas](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/farm-areas.png)

- **Farm areas** — fields, pastures, greenhouses, barns, fences, ponds, and other structures
- Color-coded **status indicators**: green (on time), yellow (due soon), red (overdue)
- **Photo documentation** for every maintenance record
- **Cost tracking** across all maintenance categories

---

### Manage Your Budget

Household finances and farm business in one place.

![Budget Overview](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/budget-overview.png)

- **Budget overview** with income, spending categories, and account balances

- **Budget vs. actual** comparison charts by month and category
- **Bill tracking** with due dates, payment status, and recurring bills
- **Transaction management** with category assignment and date tracking
- **Multiple accounts** — checking, savings, farm operations, travel fund, or any custom account
- **Bank statement import** — CSV and OFX formats with duplicate detection
- **Budget settings** — configure categories, accounts, and budget periods

---

### Farm Finances & Production

Track what your farm produces and earns.

![Farm Finances Overview](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/finances-overview.png)

- **Financial overview** — income, expenses, and profit at a glance

- **Sales tracking** — record produce, livestock, and product sales
- **Customer management** — profiles with contact info and purchase history
- **Orders and invoicing** — create orders, track status (reserved, in progress, ready, completed), generate invoices
- **Payment tracking** — deposits, partial payments, refunds with multiple methods (cash, check, Venmo, Zelle, card)
- **Invoice emailing** — send invoices and receipts directly to customers
- **Farm expense categories** — feed, vet, processing, seeds, equipment, utilities, fuel, supplies, labor, insurance, taxes, fencing, bedding

- **Homestead production** — track what you grow and raise for personal use
- **Livestock production** — processing records with cost-per-pound calculations
- **Harvest tracking** — date, quantity, and yield calculations
- **Production allocation** — track what's sold, consumed, gifted, preserved, or lost

---

### Manage Your Team

Keep your household and farm crew organized.

![Team Overview](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/team-overview.png)

- **Member profiles** with detailed dossiers — contact info, role, bio, photos
- **Team readiness assessment** — see who needs training updates, medical renewals, or gear attention

- **Detailed dossier** per member with 10 tabs: Profile, Tasks, Gear, Supplies, Training, Medical, Mentoring, Observations, Health Data, and Fitness
- **Gear inventory** — track what's assigned, what's in the pool, and what needs repair
- **Gear condition tracking** — green (ready), yellow (needs attention), red (down)
- **Supply requests** — team members can request items with urgency levels and status tracking
- **Weekly AAR** (After Action Review) — structured team reflection for continuous improvement

**Child Growth Tracking:**

- **Growth charts** for children under 13 — weight, height, and BMI percentiles plotted against CDC curves
- **Size guide** — clothing and shoe size estimates with "size up soon" alerts
- **Milestone tracking** and advanced development detection

**Health & Readiness Monitoring:**

- **Readiness assessment** — overall score with physical breakdown (autonomic recovery, cardiovascular, immune health, activity level)
- **Risk flags** — automatic alerts for low scores with recommendations
- **Vital tracking** — weight, blood pressure, heart rate, temperature, and body measurements

**Fitness Tracking:**

- **Fitness scoring** — run, ruck, swim, bike, row, strength, HIIT, mobility, and PT test scoring
- **Age and gender-adjusted standards** with tier classification (elite through minimal)
- **Workout logging** — track every session with distance, time, weight, and reps

**Training & Medical:**

- **Training records** — certifications, skills inventory, expiration tracking
- **Medical history** — health records, vaccinations, dental, vision, and renewal alerts
- **Mentoring sessions** — log coaching conversations with outcomes and goals
- **Observations** — record feedback and notes on team member performance
- **Daily check-in** — quick vital entry, mood, energy level

---

### Worker Management

Manage external workers and farm hands with multi-language support.

- **Worker profiles** with contact info, role, and language preference (English/Spanish)
- **Task assignment** — create and assign tasks to workers with priority, due date, and location
- **Task status tracking** — pending, in progress, completed, blocked (with reason)
- **Time tracking** — start/stop timers on active tasks
- **Multi-language support** — task instructions translated via DeepL API
- **Supply requests** — workers can request materials and supplies
- **Visit records** — log worker visits with task completion notes

---

### Weather Integration

- **Ambient Weather** integration — real-time data from your personal weather station every 5 minutes
- **German weather** — DWD ICON forecasts via Open-Meteo and official DWD municipal warnings use the coordinates in Settings. [Configure this fork](docker/README.md#germany).
- **Conditions tracked**: temperature (indoor/outdoor), humidity, wind speed/gust/direction, barometric pressure, rain rate, UV index, solar radiation
- **Weather alerts** — configurable thresholds for frost, freeze, heat, wind, and heavy rain
- **Frost protection emails** — automatic alerts when tonight's forecast threatens your plants
- **Cold protection emails** — alerts when animals may need blankets or shelter
- **Weather-dependent task skipping** — outdoor tasks auto-skip on bad weather days
- **Weather data caching** — works even when internet goes down

---

### AI Assistant

- **Built-in chat** powered by Claude, ChatGPT, or Ollama (local, free)
- **Context-aware** — the AI sees your garden data, animal records, weather, tasks, fitness data, budget, and production when answering questions
- **Create tasks from chat** — ask the AI to add a reminder and it creates a task
- **AI insights** — automated analysis and recommendations for garden, fitness, budget, and production
- **Knowledge base** — local documentation indexed for AI reference

---

### Notifications

[ntfy push notifications](#ntfy-push-notifications) work independently of SMTP. Email supports the following features.

- **Daily digest** — morning email with today's tasks, weather forecast, overdue items, and alerts
- **Weather alerts** — frost, freeze, heat, wind, and rain warning emails
- **Cold protection alerts** — which plants to cover, which animals need blankets
- **Task reminders** — configurable timing (15min to 2hr before due)
- **Team readiness alerts** — gear expirations, overdue training, medical renewals
- **Invoice and receipt emails** — send directly to customers
- Works with Gmail, Outlook, Yahoo, ProtonMail, or any SMTP server

---

### Configure Everything

![Settings](https://raw.githubusercontent.com/wiki/n0mad1k/isaac/images/settings.png)

- **Feature toggles** — enable only the modules you need (garden, animals, vehicles, equipment, home, farm areas, team, fitness, health, budget, farm finances, production, workers, AI chat, kiosk)
- **Role-based permissions** — Admin, Editor, Viewer, Kiosk, Farmhand, or fully custom roles with granular permission matrix
- **User management** — create accounts, assign roles, send invite links, set expiration dates
- **Weather thresholds** — set your own frost, freeze, heat, wind, and rain alert levels
- **Display settings** — 12h/24h time, theme selection, farm name, logo upload, Bible verse toggle
- **AI configuration** — choose provider, set API keys, manage knowledge base
- **Calendar sync** — bi-directional with iPhone/Android via CalDAV (Radicale included)
- **Kiosk mode** — full-screen dashboard for a dedicated barn or kitchen screen
- **Setup wizard** — guided first-run configuration for new installations
- **Audit logging** — track all changes for accountability
- **Encrypted storage** — API keys and sensitive settings encrypted at rest

---

## Why Isaac?

**Self-hosted.** Isaac stores your records in SQLite on your Raspberry Pi or Linux server. You can use local records on your home network during an internet outage. Forecast updates, remote push delivery and other external integrations require access to their respective services.

**Touch-friendly.** Designed for a Pi with a touchscreen on the barn wall, a tablet in the kitchen, or your phone in the field. Big buttons, clean interface, on-screen keyboard — works with dirty hands.

**Syncs with your phone.** CalDAV integration means Isaac's tasks and events show up in your iPhone or Android calendar. No extra app needed.

**Automates the boring stuff.** Isaac generates reminders from your plant care schedules, animal care schedules, vehicle maintenance intervals, and more. It watches the weather and alerts you before frost hits. It skips outdoor watering tasks when it rains.

**Speaks your workers' language.** Multi-language support (English/Spanish) with automatic translation for worker task instructions.

---

## Quick Start

The default setup pulls published images from GHCR on Linux AMD64. Install Git, Docker and Docker Compose. For Raspberry Pi or unpublished releases, follow the [local build instructions](docker/README.md#local-builds) after configuring `.env`.

```bash
git clone https://github.com/schulsi/isaac.git
cd isaac/docker
cp .env.example .env
```

Replace the placeholder `SECRET_KEY` in `.env` with a random value, for example the output of `openssl rand -hex 32`. Set your timezone and coordinates, then start Isaac from the same directory.

```bash
docker compose up -d
```

Open `https://<server-address>` and create your admin account. The frontend uses a self-signed certificate by default. See the [Docker guide](docker/README.md) for ports, backups and updates.

**Upgrading an existing installation?** Keep your existing configuration and encryption key. Back up your data and review the [backend recovery notes](backend/RESTORATION.md) before upgrading.

---

## Remote Access

| Method | Best For | Setup Time |
|--------|----------|------------|
| **[Tailscale](https://github.com/n0mad1k/isaac/wiki/Remote-Access#tailscale-vpn)** | Personal/family access from anywhere | 5 minutes |
| **[Cloudflare Tunnel](https://github.com/n0mad1k/isaac/wiki/Remote-Access#cloudflare-tunnel)** | Public access via custom domain | 15 minutes |

The links above describe the upstream remote access setup.

---

## Integrations

| Service | What It Does |
|---------|-------------|
| **[MQTT sensors](docs/mqtt.md)** | Monitor topics in Settings and optionally use one metric JSON topic as the weather station |
| **[Ambient Weather](https://github.com/n0mad1k/isaac/wiki/Integrations#weather-ambient-weather-network)** | Real-time weather from your station, automatic frost/heat/wind alerts |
| **[DWD ICON / Open-Meteo](https://open-meteo.com/en/docs/dwd-api)** | Fallback forecasts when no weather station is available |
| **[CalDAV](https://github.com/n0mad1k/isaac/wiki/Integrations#caldav-calendar-sync)** | Bi-directional calendar sync with iPhone and Android |
| **[ntfy](#ntfy-push-notifications)** | Push reminders, daily summaries and alerts to a shared topic |
| **[Email (SMTP)](https://github.com/n0mad1k/isaac/wiki/Integrations#email-notifications)** | Daily digest, weather alerts, task reminders, invoices |
| **[AI Assistant](https://github.com/n0mad1k/isaac/wiki/Integrations#ai-assistant)** | Farm questions answered by Claude, ChatGPT, or Ollama |
| **[Permapeople](#permapeople-lookup)** | Preview plant and variety data, look up companions and fill selected fields |
| **[PFAF](https://pfaf.org/)** | Import plant data by URL |
| **[DeepL](https://github.com/n0mad1k/isaac/wiki/Integrations)** | Automatic translation for multi-language worker support |
| **[Cloudflare Access](https://github.com/n0mad1k/isaac/wiki/Remote-Access#optional-cloudflare-access-authentication)** | Edge authentication for public-facing deployments |

---

### Permapeople lookup

Create an API key under **My API keys** in your [Permapeople account](https://permapeople.org/knowledgebase/api-docs/).
Set both values in `docker/.env` or, for a manual installation, `backend/.env`.

```dotenv
PERMAPEOPLE_KEY_ID=
PERMAPEOPLE_KEY_SECRET=
```

From `docker/`, run `docker compose up -d` after installing the update.
For a manual installation, rebuild the frontend and restart the backend.
Without keys you can still enter plant and seed data manually.

1. Open **Garden → Seeds** or **Garden → Plants**. Add a record or edit an existing one.
2. Expand **Look up on Permapeople** and search for a plant or variety. Try the botanical name if a local name returns no results. Isaac sends your search term to Permapeople through the backend. **Show companion plants** uses the public plant ID.
3. Review the result. Existing values, including form defaults, are unchecked. Select any replacements explicitly. **Apply selected fields** fills the form and appends the source to Notes. Check the seed packet and save to keep the data locally.
4. For indoor starts, select the saved seed in **Garden → Batches → New batch**. If the indoor start specifies weeks before the last frost, **Use suggested dates** fills editable dates based on the configured last frost. Check the year, temperature and local forecast before planting. The suggestion does not activate reminders by itself.

Fields vary by record. A moisture preference alone does not determine a watering interval. Set care reminders separately. Search and companion previews show up to 12 results each.

Permapeople data is provided under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Keep attribution and share adapted data under the same license when redistributing it. See the [API terms](https://permapeople.org/knowledgebase/api-docs/) for commercial access.

### ntfy push notifications

Subscribe to a topic in the ntfy app. Set `NTFY_TOPIC` in `docker/.env` or
`backend/.env` and recreate the backend container or restart the local backend.
An empty topic disables push. For a private server, set `NTFY_SERVER` to its
HTTPS base URL (default `https://ntfy.sh`) and optionally set `NTFY_TOKEN`
to a publish token.

In **Settings → Notification Categories**, admins can choose email and ntfy
independently, then save changes. Use **Test ntfy** to send a real test to
every subscriber, including from a development instance. Automatic pushes
are disabled on development instances. SMTP is optional.

- Weather warnings and task reminders default to push when a topic is set.
  Existing saved task categories keep their channel selections. Check animal
  care, plant care and maintenance separately.
- Enable daily summaries, team digests, sunset cold protection, task assignments
  and system warnings individually. Both channels use the digest times under
  **Email Notifications**.
- The topic is shared. Pushes include shared task titles and due dates.
  Worker and member-only tasks are excluded. Team digests show counts only.
  Daily summaries group up to ten tasks under **Overdue** and **Today** and include available weather and warnings.
- Garden pushes show the plant, care instruction and local time on separate lines. For example, a watering check might look like this.

  > **💧 Garden · Isaac**<br>
  > Tomatoes · Greenhouse<br>
  > Check soil and water if needed<br>
  > 🕒 28.03.2027 · 08:00

Anyone who knows an unprotected topic can read its messages. Use a protected
topic for private data.

## Documentation

See [CI and self-hosted Renovate](docs/ci-renovate.md) for pull request checks and dependency updates.

For deployment, see the [Docker guide](docker/README.md) or [manual service setup](deploy/README.md). The following guides describe upstream Isaac and may differ from this fork.

- [Installation Guide](https://github.com/n0mad1k/isaac/wiki/Installation) — Complete setup from scratch
- [Remote Access](https://github.com/n0mad1k/isaac/wiki/Remote-Access) — Tailscale and Cloudflare Tunnel
- [Integrations](https://github.com/n0mad1k/isaac/wiki/Integrations) — Weather, calendar, email, AI
- [All Features](https://github.com/n0mad1k/isaac/wiki/Features-Overview) — Everything Isaac can do
- [Troubleshooting](https://github.com/n0mad1k/isaac/wiki/Troubleshooting) — Common issues and fixes

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | Python 3.15, FastAPI, SQLite, SQLAlchemy |
| Frontend | React 19, Vite 8, Tailwind CSS 4, Recharts 3 (Node.js 26 for builds) |
| Web Server | Nginx (reverse proxy + SSL) |
| Calendar | Radicale (CalDAV server) |
| AI | Claude, ChatGPT, or Ollama |
| Platform | Raspberry Pi 4/5, any Linux server |

---

## License

**Commons Clause License** (based on MIT). Free for personal, non-commercial use.

See [LICENSE](LICENSE) for details.

---

## Support

- [GitHub Issues](https://github.com/schulsi/isaac/issues) — Bug reports and feature requests for this fork
- [Upstream Wiki](https://github.com/n0mad1k/isaac/wiki) — Documentation

---

<p align="center">
  Made with care for farmers and homesteaders
</p>
