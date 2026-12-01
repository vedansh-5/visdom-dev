---
name: staff-console-view
description: Use when adding or changing a page, model view or action in the staff console at /admin (gateway/app/admin/).
---

# Staff console views

The console is sqladmin, set up in `gateway/app/admin/panel.py`.

## Who may see and do what

- Roles are `viewer`, `support`, `admin`, `superadmin`, in
  `gateway/app/admin/roles.py`. That file decides which models a role sees,
  which it may change, and which fields it may set.
- Extra powers a superadmin can hand to admins are in
  `gateway/app/admin/permissions.py`; check them with `permissions.has(request, name)`.
- A model view extends `RoleScopedView` (read only) or `ChangeableView`
  (editable). Both check the role in `is_visible` and `is_accessible`, so the
  menu and a typed URL agree. Gate edits per request in `check_can_edit` or
  `check_can_create`, never only with the `can_*` class flags.
- A custom page extends `BaseView` with an `_allowed(request)` used by both
  `is_visible` and `is_accessible`. Register it with `admin.add_view(...)` at
  the end of `panel.py`.

## Every change is audited

- Model views are audited by sqladmin through `StaffAuditBackend`
  (`gateway/app/admin/audit.py`).
- A custom page that changes data writes its own `AdminAction` row, in the
  same transaction as the change.
- New action kinds need a readable line in `sentence()` in
  `gateway/app/admin/wording.py` and a case in `gateway/tests/test_audit_wording.py`.

## Changing rows safely

- Lock a row you check and then change with `with_for_update()`, so two staff
  members cannot race.
- Prefer reversible actions (suspend, trash) over deletes; a deleted row takes
  its audit trail with it.

## Look

Templates are in `gateway/app/admin/templates/sqladmin/` and use the `--ap-*`
tokens from `layout.html`. See the `ui-tokens` skill.

## Tests

Add or extend `gateway/tests/test_admin_*.py`: one test per role that should
and should not reach the page, and one for the audit row.
