# FlagGuard End-to-End Example

This walkthrough demonstrates a complete, safety-first workflow using FlagGuard against a local Flagsmith instance (`http://localhost:8000`) and a placeholder `Development` feature (`beta_checkout`).

> **Prerequisites:** Local Flagsmith is running, your `.env` is configured from `.env.example` (never commit `.env`), and `flagguard` is installed in your virtual environment.

---

## 1. Discover and Select an Organisation

```bash
flagguard organisations
```

Example output:

```text
Available organisations:

1. Acme Corp (ID: 1)
2. Sandbox Org (ID: 2)
```

Switch to your target organisation:

```bash
flagguard organisation switch
```

Example interaction:

```text
Available organisations:

1. Acme Corp (ID: 1)
2. Sandbox Org (ID: 2)
Select organisation number (or 'q' to cancel): 1
✓ Active organisation set to 'Acme Corp' (ID: 1).
No active project selected. Run 'flagguard project switch' to select a project.
```

---

## 2. Discover and Select a Project

```bash
flagguard projects
```

Example output:

```text
Projects in Acme Corp:

1. storefront (ID: 1)
2. billing (ID: 2)
```

Switch to your target project:

```bash
flagguard project switch
```

Example interaction:

```text
Projects in Acme Corp:

1. storefront (ID: 1)
2. billing (ID: 2)
Select project number (or 'q' to cancel): 1
✓ Active project set to 'storefront' (ID: 1).
```

Verify connectivity and active context:

```bash
flagguard doctor
```

```text
✓ Flagsmith connection successful
Active organisation: Acme Corp (ID: 1)
Active project: storefront (ID: 1)
```

---

## 3. Discover Environments and Features

```bash
flagguard environments
```

```text
     Flagsmith
    Environments
┏━━━━┳━━━━━━━━━━━━━┓
┃ ID ┃ Environment ┃
┡━━━━╇━━━━━━━━━━━━━┩
│ 1  │ Development │
│ 2  │ Production  │
└────┴─────────────┘
```

```bash
flagguard flags
```

```text
     Feature Flags
┏━━━━┳━━━━━━━━━━━━━━━┓
┃ ID ┃ Feature       ┃
┡━━━━╇━━━━━━━━━━━━━━━┩
│ 1  │ beta_checkout │
│ 2  │ dark_mode     │
└────┴───────────────┘
```

---

## 4. Inspect a Development Feature

```bash
flagguard get Development beta_checkout
```

```text
Environment: Development
Feature: beta_checkout
Enabled: False
```

---

## 5. Enable and Disable the Feature

Enable `beta_checkout` in `Development`:

```bash
flagguard enable Development beta_checkout
```

```text
Environment: Development
Feature: beta_checkout
Current state: False
Requested state: True
Apply this change? [y/N]: y
✓ Change verified and audit record saved.
Audit ID: 11111111-2222-4333-8444-555555555555
```

Verify the updated state:

```bash
flagguard get Development beta_checkout
```

```text
Environment: Development
Feature: beta_checkout
Enabled: True
```

Disable `beta_checkout` in `Development`:

```bash
flagguard disable Development beta_checkout
```

```text
Environment: Development
Feature: beta_checkout
Current state: True
Requested state: False
Apply this change? [y/N]: y
✓ Change verified and audit record saved.
Audit ID: aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee
```

*(Note: Modifying `Production` requires typing the exact canonical environment name `Production` at the confirmation prompt.)*

---

## 6. Review Audit History

```bash
flagguard audit --environment Development --feature beta_checkout
```

```text
                            FlagGuard Audit History
┏━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━┳━━━━━━━━┓
┃ Audit ID ┃ Time      ┃ Environment ┃ Feature       ┃ Change    ┃ Actor ┃ Action ┃
┡━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━╇━━━━━━━━┩
│ aaaaaaaa │ 2026-11-… │ Development │ beta_checkout │ True →    │ alice │ change │
│          │           │             │               │ False     │       │        │
│ 11111111 │ 2026-11-… │ Development │ beta_checkout │ False →   │ alice │ change │
│          │           │             │               │ True      │       │        │
└──────────┴───────────┴─────────────┴───────────────┴───────────┴───────┴────────┘
```

---

## 7. Roll Back a Verified Change

Roll back the latest verified event (`aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee`) to restore `beta_checkout` to `True`:

```bash
flagguard rollback aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee
```

```text
Environment: Development
Feature: beta_checkout
Current state: False
Restoring state: True
Apply rollback? [y/N]: y
✓ Rollback verified and recorded.
Rollback audit ID: 99999999-8888-4777-8666-555555555555
```
