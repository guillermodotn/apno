---
title: "Changelog"
description: "Release history for Apno"
---

## Unreleased

### Features

- 4-tab bottom navigation bar (`Train`, `Progress`, `History`, `Settings`) with clean distraction-free training screens
- **Night Dive Dark Mode** with reactive theme switching across all screens and charts
- **Contraction Tables**: Wonka Table (post-first-contraction countdown) and No-Contraction (NC) Table
- **Guided Breathe-Up Pacer**: animated breathing orb with `4:8 Relax`, `4-4-4-4 Box`, `5:5 Calm`, and `Tidal` presets
- **Custom Tables & Presets**: Warm-Up, Box/Square, Pyramid, and One-Breath presets plus a custom table builder
- **Progress & Phase Analytics**: all-mode Personal Bests, current & longest streaks, 7d/30d/all-time apnea volume, Free Hold progression chart with rolling trend line, Easy Phase vs. Struggle Phase chart, and smart progression hints
- **Eyes-Closed Ergonomics**: Blind-Hold mode, subtle Android haptic vibrations, quick sound mute toggle, tap ripple feedback on contractions, optional prep countdown, hold milestone cues, and recovery hook-breath prompts
- **Enhanced Table Controls**: round-by-round schedule preview, "Up next" indicator, `+15s Rest`, `Skip Breathe`, per-round contraction tracking, and accidental Stop/Back confirmation
- **Logbook & Backup**: History type/date filter chips, interactive 4-family heatmap (supporting 1–4 families per day), session notes & 1–5 relaxation ratings, session deletion, CSV export, JSON v2 export/restore, and Android share sheet
- 3-step first-run Dry-Land Safety & Onboarding guide with optional PB and difficulty setup

### Improvements & Fixes

- Auto-configure tables across Easy / Classic / Hard tiers with O2 tables safely capped at 80% of PB, manual PB override, and preserved manual settings
- Database v2 migration converting timestamps to local time and normalizing internal O2/CO2 keys
- Monotonic wall-clock timers with pause-excluded session durations and `<3s` accidental hold guard
- Scoped-storage-safe Android export (`getExternalFilesDir`) and atomic writes

---

## v0.3.1

### Features

- History pagination with infinite scroll
- Free training progress ring scaled to personal best, with gold overlay on extra cycles

### Fixes

- Fix free training personal best loaded from session history instead of a separate scores table
- Fix sound and keep-screen-on settings not being applied during training

---

## v0.3.0

### Features

- Audio feedback with sonar-style tones during training (countdown, hold, breathe, session complete)
- Session detail screen with hold time, date, status, and contraction timeline
- JSON data export from settings
- Auto-configure training tables from personal best hold time
- History accessible from navigation drawer
- Trophy icon for personal best free training hold
- Keep screen on during training sessions
- Sound and screen wake-lock toggles in settings

### Improvements

- Correct O2/CO2 table naming to match freediving terminology
- Simplified 2-phase training cycle (breathe and hold, no separate rest phase)
- Beginner-friendly default training settings
- Per-training round configuration (separate for CO2 and O2 tables)
- Completed vs incomplete sessions visually distinguished in history
- Redesigned splash screen with app logo and tagline
- Toast notifications for export feedback

### Fixes

- Fix streak text showing "0 day streak" instead of "No streak"
- Fix text clipping in about screen link cards
- Fix Unicode symbols not rendering on Android
- Fix settings not persisting across app restarts
- Fix settings not propagating to training screens on startup

---

## v0.2.1

### Fixes

- Fix status bar overlapping the app content
- Fix app not showing as compatible on some devices

### Improvements

- Show app logo on splash screen

---

## v0.2.0

### Features

- Free training contraction tracking
- Day streak tracking
- Training session history
- Session heatmap calendar
- All-time best records with persistence
- Settings screen
- Website and GitHub links in about page

### Improvements

- Navy blue color theme
- Progress circle color feedback
- Back button no longer exits the app

---

## v0.1.0

Initial release.

### Features

- O2 table training with decreasing rest intervals
- CO2 table training with increasing hold times
- Free training mode with contraction tracking
- Animated progress circle with phase-based color feedback
- Session history with heatmap calendar
- Customizable hold times, rest periods, and round counts
