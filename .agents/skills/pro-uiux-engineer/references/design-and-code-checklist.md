# UX & Engineering QA Checklist

Run through this quick audit before finalizing any UI/UX or full-stack deliverable.

## 1. UI/UX & Copy Check
- [ ] **First-glance clarity**: Can a first-time non-technical user tell what this page is for within 3 seconds?
- [ ] **Plain language**: Have internal terms (`SKU`, `CRUD`, `payload`, `null`, raw formulas) been translated into natural user language unless the user is technical?
- [ ] **Visual hierarchy**: Is there one clear primary action per screen/section? Are secondary actions visually quieter?
- [ ] **Spacing & alignment**: Are paddings, gaps, table alignments, and card heights consistent across the screen?
- [ ] **All UI states covered**: Empty states, error alerts, success feedback, and confirmation prompts on destructive actions all exist and read naturally.
- [ ] **Accessibility & responsiveness**: Sufficient color contrast, labeled form inputs, readable font sizes (`≥ 12–14px`), and clean stacking on smaller screens.

## 2. Engineering & Verification Check
- [ ] **No dead controls**: Every link, button, filter, tab, modal, and form performs real logic.
- [ ] **Server-side validation & RBAC**: Protected routes and mutations verify permissions on the server, not just in templates/JS.
- [ ] **Atomic mutations**: Related database writes use transactions so partial failures cannot corrupt state.
- [ ] **Clean code structure**: Business logic lives in dedicated service modules rather than bloated views or inline scripts.
- [ ] **Verified**: Automated tests, linters, or syntax checks were executed and passed after the final edit.
