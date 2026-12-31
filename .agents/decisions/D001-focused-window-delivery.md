---
id: D001
title: Keep focused-window delivery
date: 2026-12-30
status: accepted
principles: [P001]
goals: [G004, G006]
---

Keep [focused-window dictation](../../README.md) as implemented by the
[runtime driver](../../runtime/lulabye_launcher.py). The user rejected proposed
P009, including recording-start destination binding and clipboard recovery.

The user controls the destination through focus. A user choosing another
window before typing begins does not by itself constitute unintended delivery
under G006. P001 and G004 still protect the wording and integrity of the text.

Revisit if evidence shows software redirects input independently of the user's
actions or if the user requests a different delivery contract.
