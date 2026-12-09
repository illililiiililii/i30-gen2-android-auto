# GD13MY agent guide

Read [AGENT_README.md](AGENT_README.md) first for current evidence, safety limits, and where to resume.

Then consult [status](docs/PROJECT_STATUS.md), [next tasks](docs/NEXT_TASKS.md), and [handoff](docs/HANDOFF.md). Use [topic index](docs/INDEX.md) for targeted reading; do not load every historical report. Check git status and current commit first.

- Preserve original firmware, existing evidence, and local changes. No physical flashing, bootloader, BSP, kernel, partition or MICOM changes during emulator work.
- Keep guest USB/TLS/AAP processing and software fallback; separate host-only acceleration from deployable CE code.
- Distinguish static evidence, ARM/API tests, virtual phone, physical phone through emulator, and physical head unit. Do not claim real hardware performance without measurements.
- Use LeanREA and targeted CLI analysis when available; Serena, Code Review Graph, RTK, Ponytail, Caveman only if supported and useful. Avoid repeated full boot, full decompilation and screenshots. Preserve accuracy and regression coverage.
- Run relevant focused tests before full regression. Record conditions, baseline, results, limitations and reproduction commands. Do not commit credentials, private keys or large firmware images.
- Update status/next tasks/handoff when results change. Preserve historical evidence and consult docs/RELOCATION.md for moved paths. Never silently promote an inference to a verified fact.

## UI, frontend, and design work

Before editing any UI, frontend, visual asset, or design deliverable, read [DESIGN.md](DESIGN.md), list the project skills under `.agents/skills/`, and read each applicable `SKILL.md` plus the references needed for the task. Apply that guidance before making layout, palette, typography, or interaction decisions. Use the project's vehicle UI contract where a skill describes website-only techniques.

Use the existing UI as evidence. Inventory the affected screens, identify each screen's main task, and examine real before/after renders and interaction states. Use actual 800×480 WinCE output for firmware work, and keep a matrix distinguishing resource coverage, rendered screens, and exercised controls. A subset of screens or a browser preview does not establish whole-firmware completion. Keep upstream skills pinned and their license files intact.
