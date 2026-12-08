---
name: Elfiki-hospital / مستشفى الفكي — Royal Clinical Emerald & Gold
version: "3.0.0"
colors:
  # Light theme — Royal Medical Emerald, Warm Champagne Gold & Alabaster Pearl
  surface: "#faf9f6"
  surface-elevated: "#ffffff"
  surface-subtle: "#f0f4f2"
  surface-tint: "#e2f1ec"
  ink: "#11211d"
  ink-muted: "#526660"
  border: "#dde5e1"
  border-strong: "#bac9c3"
  primary: "#0a4d3c"
  primary-hover: "#073a2d"
  on-primary: "#ffffff"
  gold: "#a67a2c"
  emergency: "#c9313b"

  # Dark theme — Velvet Pine Obsidian, Luminous Jade & Soft Champagne Gold
  dark-surface: "#071210"
  dark-surface-elevated: "#0e1e1a"
  dark-surface-subtle: "#152a25"
  dark-surface-tint: "#10342a"
  dark-ink: "#edf5f2"
  dark-ink-muted: "#93aca4"
  dark-border: "#1e352f"
  dark-primary: "#34d399"
  dark-primary-hover: "#5ee6b4"
  dark-on-primary: "#042119"
  dark-gold: "#e2ba6a"
---

# DESIGN.md — Elfiki-hospital / مستشفى الفكي (v3)

Benchmarked against Saudi Arabia's leading hospital portals (**Dr. Sulaiman Al Habib Medical Group**, **King Faisal Specialist Hospital & Research Centre**, **Fakeeh Care**, and **Johns Hopkins Aramco Healthcare**):

1. **Authentic Medical Crest**: Original Wikimedia Commons **Rod of Asclepius** (`logo-asclepius.svg` / `logo-asclepius-dark.svg`) recolored in Royal Medical Emerald & Champagne Gold (light) and Luminous Jade & Soft Gold (dark), paired with dynamic transparent browser tab favicons (`favicon.svg` / `favicon-dark.svg`) and bilingual wordmark (`Elfiki-hospital` / `مستشفى الفكي`).
2. **Optimized Hospital Photography**: Sunlit modern Saudi hospital exterior, physician consultation clinic, and inpatient recovery suite (`static/img/`, optimized JPEGs with `decoding="async"`).
3. **Speed-to-Care Architecture**:
   - Persistent utility bar with `24/7 Emergency`, location, theme toggle, AI voice reader, and language toggle.
   - Frosted sticky navbar with crest, single-line links, and signature sculpted pill CTA buttons with circular arrow wells.
   - Daylight hero with integrated **Quick Appointment Finder** dock (Specialty → Physician → Open Slots).
   - Balanced 2+3 **Medical Departments** grid and 2-column filterable **Our Medical Specialists** directory pulling live physicians from MySQL.
   - 3-step live progress indicator + **Appointment Pass** live receipt on `/appointment`, and **Visiting Schedule Pass** on `/visit`.
   - Full Arabic RTL & BiDi support (`<bdi dir="ltr">` for phone numbers, emails, and IPs).
4. **Smooth, GPU-Friendly Motion**: Cross-document `@view-transition`, one-shot `IntersectionObserver` scroll reveals, staggered specialty filter transitions, and tactile slot/calendar micro-interactions — respecting `prefers-reduced-motion` and avoiding scroll-linked repaints.
