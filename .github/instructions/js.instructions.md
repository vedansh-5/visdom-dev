---
applyTo: "frontend/**/*.{js,jsx,css}"
---

- React with Vite; follow `frontend/eslint.config.js`.
- API calls go through `api` from `frontend/src/context/AuthContext`.
- Notifications use `useToast` from `frontend/src/components/toast/`.
- Colours, fonts and radii come from the surface's tokens: `.agents/skills/ui-tokens/SKILL.md`.
- New behaviour gets a Vitest test in a `__tests__/` folder next to the code.
