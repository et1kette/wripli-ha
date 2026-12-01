# Wripli

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

[![hacs][hacsbadge]][hacs]
![Project Maintenance][maintenance-shield]

<!--
Uncomment and customize these badges if you want to use them:

[![BuyMeCoffee][buymecoffeebadge]][buymecoffee]
[![Discord][discord-shield]][discord]
-->

<!-- ha-marketplace:exclude-start -->

**✨ Develop in the cloud:** Want to contribute or customize this integration? Open it directly in GitHub Codespaces - no local setup required!

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/et1kette/wripli-ha?quickstart=1)

<!-- ha-marketplace:exclude-end -->

## ✨ Features

Connects the water softeners, conditioners and whole-house filters you manage in the Wripli app or on
[wripli.com](https://wripli.com/) to Home Assistant.

> [!NOTE]
> This is an unofficial integration. It is not made, endorsed or supported by Water-Right, Inc. or A. O. Smith. Wripli
> offers no public API, so the integration reads the same web portal you sign in to; a change to that portal can stop
> it working until the integration is updated.

- **Water usage**: water used today, current flow and the peak flow of the last 7 days
- **Regeneration**: remaining softening capacity and the days until the next regeneration
- **Status**: the error count the portal reports, and a problem sensor for automations
- **Controls**: vacation mode, start a regeneration now, and silence alarms
- **Every system on your account**: each one becomes its own device

**This integration sets up the following platforms.**

| Platform        | Description                                                                                                  |
| --------------- | ------------------------------------------------------------------------------------------------------------ |
| `sensor`        | Current flow, water used today, peak flow, capacity remaining, days until regeneration, errors, WiFi network |
| `binary_sensor` | Problem: on while the portal reports errors                                                                  |
| `switch`        | Vacation mode                                                                                                |
| `button`        | Regenerate now, silence alarms                                                                               |

## 🚀 Quick Start

### Step 1: Install the Integration

**Prerequisites:** Home Assistant 2026.11 or newer, which has the Marketplace built in (**Settings** → **Marketplace**).

In the Marketplace, open this repository and select **Download**. It loads right away, without a restart.

<!-- ha-marketplace:exclude-start -->

Click the button below to open this repository in the Marketplace:

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=et1kette&repository=wripli-ha&category=integration)

On a Home Assistant version before 2026.11, if this integration still supports it, install [HACS](https://hacs.xyz/) (Home Assistant Community Store) first, add this repository there as a custom repository, download it, and restart Home Assistant.

> [!NOTE]
> The My Home Assistant redirect will first take you to a landing page. Click the button there to open your Home Assistant instance.

<details>
<summary><strong>Manual Installation (Advanced)</strong></summary>

If you prefer not to use the Marketplace:

1. Download the `custom_components/wripli/` folder from this repository
2. Copy it to your Home Assistant's `custom_components/` directory
3. Restart Home Assistant

</details>
<!-- ha-marketplace:exclude-end -->

### Step 2: Add and Configure the Integration

**Important:** Install the integration first (see Step 1).

#### Option 1: One-Click Setup (Quick)

Click the button below to open the configuration dialog:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=wripli)

Follow the setup wizard:

1. Enter the email address you sign in to Wripli with
2. Enter your Wripli password
3. Click Submit

Every system on your account is added as its own device.

#### Option 2: Manual Configuration

1. Go to **Settings** → **Devices & Services**
2. Click **"+ Add Integration"**
3. Search for "Wripli"
4. Follow the same setup steps as Option 1

### Step 3: Start Using!

Find all entities in **Settings** → **Devices & Services** → **Wripli** → click on a device. The readings refresh every
five minutes; the portal itself updates today's water usage once an hour.

## Available Entities

### Sensors

- **Current flow**: the flow through the system right now, in gallons per minute, updated every few seconds
- **Water used today**: gallons used today, added up from the portal's hourly usage table. Each hour arrives once the
  portal publishes it, about 15–20 minutes after the hour ends. Use it in the energy dashboard's water section
- **Peak flow, last 7 days**: the highest flow of the past week, in gallons per minute
- **Capacity remaining**: gallons the system can still treat before it needs to regenerate, updated every few
  seconds
- **Days until regeneration**: the countdown the portal shows
- **Errors** (diagnostic): the number of errors the portal reports for the system
- **WiFi network** (diagnostic, disabled by default): the network the system is connected to

Home Assistant converts gallons to liters if your system uses metric units.

### Binary Sensor

- **Problem**: on while the portal reports at least one error

### Switch

- **Vacation mode**: the same setting as the Vacation Mode button in the Wripli portal

### Buttons

- **Regenerate now**: starts a regeneration immediately, like the portal's Immediate Regen button. It uses salt and
  water, and the system cannot treat water until it finishes
- **Silence alarms**: silences the system's alarms, like the portal's Silence Alarms button

## Custom Services

The integration provides an action for automations and scripts:

### `wripli.refresh_data`

Fetch the current state of every system on the account immediately instead of waiting for the next poll.

| Field             | Required | Description                   |
| ----------------- | -------- | ----------------------------- |
| `config_entry_id` | Yes      | The Wripli account to refresh |

**Example:**

```yaml
action: wripli.refresh_data
data:
  config_entry_id: 01JG3T2Q6Z9K4V8P0N5R7X2M1A
```

## Configuration Options

| Name     | Required | Description                                  |
| -------- | -------- | -------------------------------------------- |
| Email    | Yes      | The email address you sign in to Wripli with |
| Password | Yes      | Your Wripli password                         |

There are no further options. To change the password, open the integration's **3 dots menu** → **Reconfigure**.

## Troubleshooting

### Sign-in problems

When Wripli no longer accepts the stored password, Home Assistant asks you to sign in again:

1. Go to **Settings** → **Devices & Services**
2. Look for the **"Action Required"** message on the Wripli integration
3. Enter your current Wripli password and click Submit

You can also replace the password at any time with **3 dots menu** → **Reconfigure**.

### Entities are unavailable

1. Check that you can sign in at [wripli.com](https://wripli.com/) and see your system there
2. Check Home Assistant's internet connection
3. If the portal works but the entities stay unavailable, the portal may have changed. Download the diagnostics
   (Settings → Devices & Services → Wripli → 3 dots → Download diagnostics) and open an issue

### Enable Debug Logging

To enable debug logging for this integration, add the following to your `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.wripli: debug
```

<!-- ha-marketplace:exclude-start -->

## 🤝 Contributing

Contributions are welcome! Please open an issue or pull request if you have suggestions or improvements.

You have two options to set up a development environment — expand below for full details.

<details>
<summary><strong>Development Setup</strong></summary>

Both options provide the same fully-configured environment with Home Assistant, Python 3.14, Node.js LTS, and all necessary tools.

### Option 1: GitHub Codespaces (Recommended) ☁️

Develop directly in your browser without installing anything locally!

1. Click the green **"Code"** button in this repository
2. Switch to the **"Codespaces"** tab
3. Click **"Create codespace on main"**
4. **Wait for setup** (2-3 minutes first time) — everything installs automatically
5. **Review and commit** your changes in the Source Control panel (`Ctrl+Shift+G`)

> [!TIP]
> Codespaces gives you **60 hours/month free** for personal accounts. When you start Home Assistant (`script/develop`), port 8123 forwards automatically.

### Option 2: Local Development with VS Code 💻

#### Prerequisites

You'll need these installed locally:

- **A Docker-compatible container engine** — see options by platform:

  | Option                                                                                                                   | 🍎 macOS | 🐧 Linux | 🪟 Windows | Notes                                                                                                                                                                                                                                     |
  | ------------------------------------------------------------------------------------------------------------------------ | :------: | :------: | :--------: | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | [Docker Desktop](https://www.docker.com/products/docker-desktop/)                                                        |    ✅    |    ✅    |     ✅     | **Easiest starting point for all platforms.** GUI-based, well-documented, one installer. Uses WSL2 as default backend on Windows (Hyper-V also available). Installation requires admin rights; daily use does not. Free for personal use. |
  | [OrbStack](https://orbstack.dev/) ⭐                                                                                     |    ✅    |    —     |     —      | **Recommended for macOS** once Docker Desktop feels slow. Starts in ~2s, much lighter on RAM/CPU, full Docker API compatibility. Free for personal use.                                                                                   |
  | [Docker CE](https://docs.docker.com/engine/install/) (native) ⭐                                                         |    —     |    ✅    |     —      | **Recommended for Linux.** Install directly via your package manager — no VM, no GUI, no overhead. Free.                                                                                                                                  |
  | [WSL2](https://learn.microsoft.com/windows/wsl/install) + [Docker CE](https://docs.docker.com/engine/install/ubuntu/) ⭐ |    —     |    —     |     ✅     | **Recommended for Windows** once you're comfortable with WSL2. Docker runs natively inside WSL2 — no GUI overhead. Requires one-time WSL2 setup. Free.                                                                                    |
  | [Rancher Desktop](https://rancherdesktop.io/)                                                                            |    ✅    |    ✅    |     ✅     | Open source by SUSE. GUI-based, uses WSL2 on Windows. Good alternative to Docker Desktop. Free.                                                                                                                                           |
  | [Colima](https://github.com/abiosoft/colima)                                                                             |    ✅    |    ✅    |     —      | CLI-only, very lightweight. Good for terminal-focused workflows. Free.                                                                                                                                                                    |

- **VS Code** with the [Dev Containers extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)
- **Git** — macOS and Linux usually have it already; see below if not, or to get a newer version:
  - **🍎 macOS:** The system Git (`xcode-select --install`) works fine. Recommended: `brew install git` ([Homebrew](https://brew.sh/)) for a current version.
  - **🐧 Linux:** Usually pre-installed. If not: `sudo apt install git` (or your distro's equivalent).
  - **🪟 Windows + WSL2 ⭐:** Install Git _inside WSL2_ with `sudo apt install git`. Git on Windows itself is not needed — VS Code clones and operates entirely within WSL2.
  - **🪟 Windows + Docker Desktop:** Install via `winget install Git.Git` or download [Git for Windows](https://git-scm.com/download/win).
- **Hardware** — the devcontainer runs a full Home Assistant instance including Python tooling:

  |          | Minimum    | Recommended                           |
  | -------- | ---------- | ------------------------------------- |
  | **RAM**  | 8 GB       | 16 GB or more                         |
  | **CPU**  | 4 cores    | 8 cores or more                       |
  | **Disk** | 10 GB free | 20 GB free (SSD strongly recommended) |

> [!TIP]
> **Not sure which Docker option to pick?** Start with [Docker Desktop](https://www.docker.com/products/docker-desktop/) — it works on all platforms, has a GUI, and needs no extra setup. The ⭐ options are faster alternatives once you're comfortable. macOS and Linux offer the best devcontainer experience — containers run with no extra VM layer and file I/O is fast. Windows works well too; this integration uses named container volumes (files live inside WSL2, not on the Windows drive) to keep performance acceptable.

> [!NOTE]
> **New to Dev Containers?** See the [VS Code Dev Containers documentation](https://code.visualstudio.com/docs/devcontainers/containers#_system-requirements) for system requirements and how to install the extension. **Once the extension is installed, you're done** — this repository already ships a complete devcontainer configuration. You don't need to follow the rest of the VS Code guide; the setup steps below are all that's needed.

#### Setup Steps

1. **Clone in a Dev Container:**

   **🍎 macOS / 🐧 Linux:** Clone the repository and open the folder in VS Code → click **"Reopen in Container"** when prompted (or `F1` → **"Dev Containers: Reopen in Container"**).

   **🪟 Windows:** In VS Code, press `F1` → **"Dev Containers: Clone Repository in Named Container Volume..."** and enter the repository URL. This keeps files inside WSL2 for best I/O performance.

2. Wait for the container to build (2-3 minutes first time)

3. **Review and commit** changes in Source Control (`Ctrl+Shift+G`)

4. **Start developing**:

   ```bash
   script/develop  # Home Assistant runs at http://localhost:8123
   ```

> [!NOTE]
> Both Codespaces and local DevContainer provide the exact same experience. The only difference is where the container runs (GitHub's cloud vs. your machine).

### Option 3: Without a Dev Container 🧑‍💻

Claude Code, Codex, OpenCode or GitHub Copilot can work on the repository directly — on your machine or in their
cloud environments. When a session starts, the agent's hook prepares the checkout: in a Claude Code cloud session it
installs everything by itself, and Codex cloud picks up the install command from `AGENTS.md`. Nothing has to be
configured in the cloud environment.

On your own machine, install [mise](https://mise.jdx.dev/getting-started.html) for the pinned tool versions (optional,
the scripts fall back to what is on your `PATH`) and run:

```bash
script/setup/bootstrap  # Python, the tools from mise.toml, Home Assistant and the test dependencies
script/develop          # Home Assistant runs at http://localhost:8123
```

</details>
<!-- ha-marketplace:exclude-end -->

---

## 🤖 AI-Assisted Development

> [!NOTE]
> **Transparency Notice:** This integration was developed with assistance from AI coding agents (GitHub Copilot,
> Claude, and others). AI assistance by itself neither guarantees nor rules out software quality. To make an informed
> installation decision, review the project's stated maturity, known limitations, automated test coverage, real-device
> testing, and the extent of human review. The maintainer should replace the fields below with accurate project-specific
> details rather than implying checks that were not performed. See the blueprint's [`AI_POLICY.md`](AI_POLICY.md) for
> guidance.
>
> - **AI assistance:** limited / substantial / predominant
> - **Human review:** complete / partial / spot-checked / not performed
> - **Automated tests:** [describe or state "not performed"]
> - **Real-device or service testing:** [describe or state "not performed"]
> - **Work behind it:** [devices or accounts tested, how long it has been maintained, or state "not stated"]
> - **Maturity and known limitations:** [describe]
>
> If you encounter unexpected behavior, please [open an issue](../../issues) on GitHub.
>
> _This section can be removed or modified if AI assistance was not used in your integration's development._

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

**Made with ❤️ by [@et1kette][user_profile]**

---

[commits-shield]: https://img.shields.io/github/commit-activity/y/et1kette/wripli-ha.svg?style=for-the-badge
[commits]: https://github.com/et1kette/wripli-ha/commits/main
[hacs]: https://www.hacs.xyz/docs/marketplace/
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[license-shield]: https://img.shields.io/github/license/et1kette/wripli-ha.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-%40et1kette-blue.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/et1kette/wripli-ha.svg?style=for-the-badge
[releases]: https://github.com/et1kette/wripli-ha/releases
[user_profile]: https://github.com/et1kette

<!-- Optional badge definitions - uncomment if needed:
[buymecoffee]: https://www.buymeacoffee.com/jpawlowski
[buymecoffeebadge]: https://img.shields.io/badge/buy%20me%20a%20coffee-donate-yellow.svg?style=for-the-badge
[discord]: https://discord.gg/Qa5fW2R
[discord-shield]: https://img.shields.io/discord/330944238910963714.svg?style=for-the-badge
-->
