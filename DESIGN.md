---
name: Elfiki-hospital / مستشفى الفكي — Architectural Clinical Edition
version: "4.0.0"
colors:
  # Light theme — Warm Architectural Stone, Crisp White & Deep Clinical Emerald
  surface: "#f6f5f1"
  surface-elevated: "#ffffff"
  surface-subtle: "#efede7"
  surface-tint: "#e8f1ee"
  ink: "#161c1a"
  ink-muted: "#56635e"
  border: "rgba(22, 28, 26, 0.11)"
  primary: "#0b5240"
  primary-hover: "#083f31"
  on-primary: "#ffffff"
  gold: "#946c27"
  emergency: "#c6343d"

  # Dark theme — Calm Architectural Graphite (low-saturation neutrals, zero neon tint)
  dark-surface: "#111312"
  dark-surface-elevated: "#171a19"
  dark-surface-subtle: "#1f2321"
  dark-surface-tint: "#1b2824"
  dark-ink: "#eff2f0"
  dark-ink-muted: "#9ca6a1"
  dark-border: "rgba(239, 242, 240, 0.10)"
  dark-primary: "#39b88c"
  dark-primary-hover: "#52cba0"
  dark-on-primary: "#0b1914"
  dark-gold: "#d6b168"
---

# DESIGN.md — Elfiki-hospital / مستشفى الفكي (v4 Unslop Architectural Redesign)

Crafted with anti-AI-slop design discipline (inspired by `heydamir/unslop` and top international & Saudi clinical portals):

1. **Quiet Chrome, Real Content**: Zero ambient background color blobs, zero glowing shadows, zero pill-inside-pill buttons, zero gradient hover bars, and zero pulsing status dots. Restraint and `1px` hairlines let clinical photography and typography lead.
2. **Matched Bilingual Typography**: **IBM Plex Sans** (Latin) + **IBM Plex Sans Arabic** (Arabic) from the same type family so mixed Arabic/English doctor names, numbers, and schedules share identical stroke weight and optical rhythm.
3. **Subject-Accurate Clinical Photography**: Authentic hospital exterior, panoramic dental X-ray clinic, sunlit psychology consultation, live cardiac echocardiogram Doppler monitor, clinical dermatoscope exam, and MRI orthopedic suite — all color-harmonized and compressed (`26–60 KB` per department photo, `loading="lazy"`, `decoding="async"`).
4. **Clear, Fast-Scanning Architecture**:
   - Unobstructed daylight hero followed cleanly by a full-width architectural **Quick Appointment Finder** band (zero hero overlap).
   - Balanced 2+3 editorial **Medical Departments** photo grid.
   - Flat, border-separated 2-column **Specialists Directory** replacing repetitive floating card cages.
   - 60fps scroll performance (`content-visibility: auto`, zero nested `backdrop-filter`, one-shot `IntersectionObserver` reveals).
