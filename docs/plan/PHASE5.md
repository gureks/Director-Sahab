# Phase 5: Internal Publisher, Comment-to-DM Automations, Analytics & Anti-Shadowban Shield

## Goal
Absorb Postiz and ManyChat functionality natively, add external post-publish webhook connectors (`outside.news`), and enforce multi-persona anti-shadowban protections.

## Key Deliverables
- [ ] **Multi-Platform Variant Packager:** Generate platform-specific final cuts (Instagram Reels Comment-to-DM outro vs. YouTube Shorts link/pinned-comment outro).
- [ ] **OAuth Linker & Anti-Shadowban Scheduler:** Isolated OAuth tokens & optional per-creator proxy routing (`proxy_config`), staggered release jitter (`+35 to +90 mins`), and 48-hour cross-persona topic collision lock.
- [ ] **Meta Webhook Listener, Analytics & External Syndication:** `GET`/`POST /api/v1/webhooks/meta` for Comment-to-DM & comment replies, unified post metrics dashboard, and configurable outbound `POST` webhook dispatcher (`outside.news` connector).
