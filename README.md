# CipherVault — Password Strength Analyzer & Security Lab

A portfolio-grade, privacy-first **Password Strength Analyzer**, **HIBP k-Anonymity Breach Checker**, **CSPRNG Credential Generator**, and **Creative Authentication Portal** built with **FastAPI**, **SQLite**, **Jinja2**, and **Vanilla HTML/CSS/JavaScript**.

---

## Key Features

### 1. Advanced Strength Analysis Engine
- **Entropy Calculation (Bits)**: Computes both theoretical character-pool entropy and diversity-adjusted effective entropy.
- **Multi-Tier Crack Time Estimation**:
  - **Online Throttled** (`100 guesses/sec`)
  - **Offline Fast-Hash** (`10B guesses/sec` — MD5/SHA-1/NTLM)
  - **GPU Cluster Rig** (`100B guesses/sec`)
- **Pattern & Dictionary Diagnostics**:
  - Detects keyboard walks (`qwerty`, `asdf`, `1qaz2wsx`)
  - Detects repeated characters & repeated substrings (`aaa`, `abcabc`)
  - Detects ascending/descending sequences (`1234`, `abcd`, `9876`)
  - Detects years & date formats (`1998`, `2026`, `12/05/1999`)
  - Detects leetspeak substitutions (`P@ssw0rd!`, `l3tm31n`, `4dm1n`)
  - Checks against a curated top breached passwords dictionary
  - Optional `zxcvbn` auxiliary evaluation when installed

### 2. Zero-Knowledge Have I Been Pwned (HIBP) Breach Check
- Implements the HIBP Pwned Passwords **k-Anonymity** protocol:
  1. Computes the SHA-1 digest locally in the browser using the Web Crypto API (`crypto.subtle.digest`).
  2. Sends **only the first 5 hex characters** of the hash to `https://api.pwnedpasswords.com/range/{prefix}` (with optional `/api/breach-prefix/{prefix}` fallback).
  3. Compares returned suffixes strictly locally — the password and full hash never leave your device.

### 3. Modern, Accessible UI & Creative Login Portal
- **Sentinel Vault Auth Portal (`/login`, `/register`)**: Interactive HTML5 constellation canvas, reactive SVG lock/shield dial, Caps Lock warning, live signup strength meter, and one-click demo access (`demo` / `CipherDemo!2026`).
- **Real-Time Strength Meter**: 5-tier color-coded bar (`Very Weak` to `Very Strong`) with `role="progressbar"` and `aria-live` updates.
- **Controls**: Show/hide toggle, copy button, `Esc`/clear button, **Dark / Light Mode** toggle persisted in `localStorage`, and full keyboard/ARIA support.

### 4. Cryptographic Password & Passphrase Generator
- Client-side CSPRNG powered by `window.crypto.getRandomValues` (and Python `secrets` on `/api/generate`).
- **Random Mode**: Adjustable length (`8–64`), character classes (`A–Z`, `a–z`, `0–9`, symbols), and **Exclude Ambiguous** (`I, l, 1, O, 0, o`) toggle.
- **Passphrase Mode**: Adjustable word count (`3–8`) and separator (`-`, `.`, `_`, space).

### 5. Security, Privacy & Extras
- **Zero-Storage Guarantee**: All password strength calculations run locally in the browser; analyzed passwords are **never stored or logged** on the server.
- **Custom Password Policy Engine**: Presets (*NIST-Style*, *Balanced*, *Enterprise Strict*) plus customizable rule toggles persisted per user (`GET/PUT /api/policy`).
- **Educational Attack Guide**: Interactive cards explaining Brute-Force, Dictionary/Leetspeak, Credential Stuffing, and k-Anonymity.

---

## Screenshots

> Add screenshots of the Dark/Light dashboard and Sentinel Vault login portal in `docs/screenshots/` after launching locally:
> - `docs/screenshots/login-portal.png` — Creative Sentinel Vault Login & Registration Portal
> - `docs/screenshots/analyzer-dark.png` — Password Strength Analyzer (Dark Mode)
> - `docs/screenshots/analyzer-light.png` — Password Strength Analyzer & Policy Panel (Light Mode)

---

## Project Structure

```
password-strength-analyzer/
├── app.py                          # FastAPI app factory & Uvicorn entry point
├── requirements.txt                # Python dependencies
├── README.md
├── .gitignore
├── backend/
│   ├── __init__.py
│   ├── config.py                   # Runtime settings & secret management
│   ├── database.py                 # SQLite schema (users, sessions, login_attempts, user_policies)
│   ├── security.py                 # PBKDF2-HMAC-SHA256, sessions, CSRF, rate limiting
│   ├── analyzer.py                 # Python strength engine, policy evaluator & CSPRNG
│   ├── breach.py                   # HIBP k-anonymity prefix client
│   └── routes/
│       ├── __init__.py
│       ├── auth.py                 # /login, /register, /logout, /api/auth/*
│       └── analyzer.py             # /, /api/analyze, /api/generate, /api/breach-prefix, /api/policy
├── static/
│   ├── css/
│   │   ├── theme.css               # Shared Dark/Light CSS variables & accessibility helpers
│   │   ├── auth.css                # Login portal styles
│   │   └── app.css                 # Analyzer dashboard styles
│   └── js/
│       ├── theme.js                # Dark/Light theme controller
│       ├── auth.js                 # Constellation canvas & Sentinel Vault reactivity
│       ├── analyzer_engine.js      # Client-side analysis, generator & HIBP k-anonymity
│       └── app.js                  # Dashboard UI & policy controller
├── templates/
│   ├── auth.html                   # Login & signup page
│   └── index.html                  # Main analyzer workspace
└── tests/
    ├── test_analyzer.py            # Scoring, entropy, crack-time, leetspeak, date & policy tests
    ├── test_breach.py              # HIBP k-anonymity unit tests (mocked HTTP)
    └── test_app.py                 # Auth, rate-limit, policy API & zero-storage integration tests
```

---

## Setup & Running Locally

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
   *(Optional)* For auxiliary `zxcvbn` scoring:
   ```bash
   pip install zxcvbn
   ```

2. **Start the server**:
   ```bash
   python3 app.py
   # or
   uvicorn app:app --reload --port 8000
   ```

3. **Open in browser**:
   Navigate to `http://127.0.0.1:8000` (redirects to `/login`; click **Fill Demo** or register a new account).

4. **Run the test suite**:
   ```bash
   pytest -v
   ```
