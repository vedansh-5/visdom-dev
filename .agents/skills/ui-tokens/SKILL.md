---
name: ui-tokens
description: Use when writing or changing CSS, JSX styles or console templates, choosing a colour, font, radius or shadow, or reviewing a screen for visual consistency.
---

# Colours, fonts and shapes

Each surface has one set of tokens. Use the tokens of the surface you are in.
Do not add a raw hex, `rgb()`, font stack or radius where a token exists, and
do not borrow tokens from another surface.

| Surface | Files | Tokens, defined in |
|---|---|---|
| Public pages: start, pricing, contact, legal | `frontend/src/css/start*.css`, `site.css`, `pricing.css`, `contact.css` | `--pub-*`, `frontend/src/css/public-theme.css` |
| Signed-in dashboard | `frontend/src/css/index.css`, `workspaces.css` | `--vc-*`, the second `:root` in `index.css` |
| Sign-in and register screens | `AuthShell.jsx`, `Register.jsx`, `ProtectedRoute.jsx` | the first `:root` in `index.css` (`--visdom-bg`, `--panel-*`, `--text-*`, `--btn-*`), matching visdom's own look |
| Staff console | `gateway/app/admin/templates/sqladmin/` | `--ap-*`, top of `layout.html` |
| Toasts | `frontend/src/css/toast.css` | must match visdom's own `js/toasts/` module |

## When no token fits

Add the token to the surface's token block first, then use it. Name it for what
it is for (`--vc-warning`), not for what it looks like.

## Checking a change

- `grep -nE "#[0-9a-fA-F]{3,8}\b|rgba?\(" <file>` should only hit token lines.
- Look at the screen at 375px and 1280px wide, and in the browser's dark
  scheme if the surface supports it.
- Put before and after screenshots in the pull request.

## Known drift

The four token sets grew separately: two navies (`#3d5b99`, `#3b5998`), three
blues, three font stacks and radii from 2px to 14px. Do not spread the drift.
Unifying them is its own change, not part of a feature.
