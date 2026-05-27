# OpenClaw Setup

Minimal public setup notes for a local OpenClaw install.

## Local Version

This setup was checked with:

```bash
openclaw --version
```

Expected local result at the time this repo was created:

```text
OpenClaw 2026.4.2 (d74a122)
```

## Basic Setup

Run the guided setup:

```bash
openclaw setup
```

Or use the broader onboarding flow:

```bash
openclaw onboard
```

Check health:

```bash
openclaw doctor
openclaw status
```

Start the local gateway:

```bash
openclaw gateway
```

For isolated testing, use the dev profile:

```bash
openclaw --dev gateway
```

Open the dashboard:

```bash
openclaw dashboard
```

## Useful Commands

```bash
openclaw configure
openclaw config validate
openclaw models --help
openclaw channels --help
openclaw message --help
openclaw cron --help
openclaw security --help
```

## Safety Notes

- Do not commit `.env` files, tokens, local state, logs, QR codes, or channel credentials.
- Keep public examples generic.
- Use `openclaw --dev ...` when testing so state is isolated under a dev profile.
- Review scheduled jobs with `openclaw cron list` before enabling automation.

## Docs

OpenClaw CLI docs:

```text
https://docs.openclaw.ai/cli
```
