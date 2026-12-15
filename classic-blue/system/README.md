# Classic blue across visdom.dev

These 55 views compare the main branch at `c16ae769` with the updated pull request. Both builds use the same sample data in Chromium at 1280 × 900 and 375 × 812. Page images include the full scroll height. Dialogs show the viewport when opened.

[Desktop comparison](overview-1280.png) · [Phone comparison](overview-375.png)

## Public pages

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| Start | `/` | [Before](before/1280/start.png) · [After](after/1280/start.png) | [Before](before/375/start.png) · [After](after/375/start.png) |
| Sign in | `/login` | [Before](before/1280/login.png) · [After](after/1280/login.png) | [Before](before/375/login.png) · [After](after/375/login.png) |
| Register | `/register` | [Before](before/1280/register.png) · [After](after/1280/register.png) | [Before](before/375/register.png) · [After](after/375/register.png) |
| Forgot password | `/forgot-password` | [Before](before/1280/forgot.png) · [After](after/1280/forgot.png) | [Before](before/375/forgot.png) · [After](after/375/forgot.png) |
| Password reset with email disabled | `/forgot-password` | [Before](before/1280/forgot-unavailable.png) · [After](after/1280/forgot-unavailable.png) | [Before](before/375/forgot-unavailable.png) · [After](after/375/forgot-unavailable.png) |
| Reset password form | `/reset-password#token=preview` | [Before](before/1280/reset.png) · [After](after/1280/reset.png) | [Before](before/375/reset.png) · [After](after/375/reset.png) |
| Expired or missing reset link | `/reset-password` | [Before](before/1280/reset-invalid.png) · [After](after/1280/reset-invalid.png) | [Before](before/375/reset-invalid.png) · [After](after/375/reset-invalid.png) |
| Privacy | `/privacy` | [Before](before/1280/privacy.png) · [After](after/1280/privacy.png) | [Before](before/375/privacy.png) · [After](after/375/privacy.png) |
| Cookies | `/cookies` | [Before](before/1280/cookies.png) · [After](after/1280/cookies.png) | [Before](before/375/cookies.png) · [After](after/375/cookies.png) |
| Page not found | `/missing-page` | [Before](before/1280/not-found.png) · [After](after/1280/not-found.png) | [Before](before/375/not-found.png) · [After](after/375/not-found.png) |

## Workspace dashboard

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| Workspaces | `/?tab=workspaces` | [Before](before/1280/dashboard-workspaces.png) · [After](after/1280/dashboard-workspaces.png) | [Before](before/375/dashboard-workspaces.png) · [After](after/375/dashboard-workspaces.png) |
| Members | `/?tab=members` | [Before](before/1280/dashboard-members.png) · [After](after/1280/dashboard-members.png) | [Before](before/375/dashboard-members.png) · [After](after/375/dashboard-members.png) |
| Keys & API | `/?tab=keys` | [Before](before/1280/dashboard-keys.png) · [After](after/1280/dashboard-keys.png) | [Before](before/375/dashboard-keys.png) · [After](after/375/dashboard-keys.png) |
| Shared Links | `/?tab=shared` | [Before](before/1280/dashboard-shared.png) · [After](after/1280/dashboard-shared.png) | [Before](before/375/dashboard-shared.png) · [After](after/375/dashboard-shared.png) |
| Usage | `/?tab=usage` | [Before](before/1280/dashboard-usage.png) · [After](after/1280/dashboard-usage.png) | [Before](before/375/dashboard-usage.png) · [After](after/375/dashboard-usage.png) |
| Billing | `/?tab=billing` | [Before](before/1280/dashboard-billing.png) · [After](after/1280/dashboard-billing.png) | [Before](before/375/dashboard-billing.png) · [After](after/375/dashboard-billing.png) |

## Workspace dialogs

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| Select a workspace | `/?tab=workspaces` | [Before](before/1280/workspace-select.png) · [After](after/1280/workspace-select.png) | [Before](before/375/workspace-select.png) · [After](after/375/workspace-select.png) |
| Create a workspace | `/?tab=workspaces` | [Before](before/1280/workspace-create.png) · [After](after/1280/workspace-create.png) | [Before](before/375/workspace-create.png) · [After](after/375/workspace-create.png) |
| Delete workspace confirmation | `/?tab=workspaces` | [Before](before/1280/workspace-delete.png) · [After](after/1280/workspace-delete.png) | [Before](before/375/workspace-delete.png) · [After](after/375/workspace-delete.png) |
| Invite a collaborator | `/?tab=members` | [Before](before/1280/workspace-invite.png) · [After](after/1280/workspace-invite.png) | [Before](before/375/workspace-invite.png) · [After](after/375/workspace-invite.png) |
| Edit profile | `/` | [Before](before/1280/profile.png) · [After](after/1280/profile.png) | [Before](before/375/profile.png) · [After](after/375/profile.png) |
| Join via a shared link | `/share/:linkId` | [Before](before/1280/join.png) · [After](after/1280/join.png) | [Before](before/375/join.png) · [After](after/375/join.png) |
| Password-protected shared link | `/share/:linkId` | [Before](before/1280/join-password.png) · [After](after/1280/join-password.png) | [Before](before/375/join-password.png) · [After](after/375/join-password.png) |

## Staff console

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| Staff sign-in | `/login?next=%2Fadmin%2F` | [Before](before/1280/staff-login.png) · [After](after/1280/staff-login.png) | [Before](before/375/staff-login.png) · [After](after/375/staff-login.png) |
| Overview | `/admin/` | [Before](before/1280/staff-overview.png) · [After](after/1280/staff-overview.png) | [Before](before/375/staff-overview.png) · [After](after/375/staff-overview.png) |
| Permissions | `/admin/permissions` | [Before](before/1280/staff-permissions.png) · [After](after/1280/staff-permissions.png) | [Before](before/375/staff-permissions.png) · [After](after/375/staff-permissions.png) |
| Limit bypass | `/admin/limit-bypass` | [Before](before/1280/staff-limit-bypass.png) · [After](after/1280/staff-limit-bypass.png) | [Before](before/375/staff-limit-bypass.png) · [After](after/375/staff-limit-bypass.png) |
| Cleanup | `/admin/janitor` | [Before](before/1280/staff-cleanup.png) · [After](after/1280/staff-cleanup.png) | [Before](before/375/staff-cleanup.png) · [After](after/375/staff-cleanup.png) |
| Missing staff record | `/admin/user/details/:missing` | [Before](before/1280/staff-404.png) · [After](after/1280/staff-404.png) | [Before](before/375/staff-404.png) · [After](after/375/staff-404.png) |

## Staff lists

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| Users | `/admin/user/list` | [Before](before/1280/staff-user-list.png) · [After](after/1280/staff-user-list.png) | [Before](before/375/staff-user-list.png) · [After](after/375/staff-user-list.png) |
| Staff accounts | `/admin/admin-user/list` | [Before](before/1280/staff-staff-list.png) · [After](after/1280/staff-staff-list.png) | [Before](before/375/staff-staff-list.png) · [After](after/375/staff-staff-list.png) |
| Workspaces | `/admin/workspace/list` | [Before](before/1280/staff-workspace-list.png) · [After](after/1280/staff-workspace-list.png) | [Before](before/375/staff-workspace-list.png) · [After](after/375/staff-workspace-list.png) |
| Memberships | `/admin/membership/list` | [Before](before/1280/staff-membership-list.png) · [After](after/1280/staff-membership-list.png) | [Before](before/375/staff-membership-list.png) · [After](after/375/staff-membership-list.png) |
| API keys | `/admin/api-key/list` | [Before](before/1280/staff-key-list.png) · [After](after/1280/staff-key-list.png) | [Before](before/375/staff-key-list.png) · [After](after/375/staff-key-list.png) |
| Invites | `/admin/workspace-invite/list` | [Before](before/1280/staff-invite-list.png) · [After](after/1280/staff-invite-list.png) | [Before](before/375/staff-invite-list.png) · [After](after/375/staff-invite-list.png) |
| Audit trail | `/admin/admin-action/list` | [Before](before/1280/staff-audit-list.png) · [After](after/1280/staff-audit-list.png) | [Before](before/375/staff-audit-list.png) · [After](after/375/staff-audit-list.png) |

## Staff records

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| User detail | `/admin/user/details/:id` | [Before](before/1280/staff-user-detail.png) · [After](after/1280/staff-user-detail.png) | [Before](before/375/staff-user-detail.png) · [After](after/375/staff-user-detail.png) |
| Staff account detail | `/admin/admin-user/details/:id` | [Before](before/1280/staff-staff-detail.png) · [After](after/1280/staff-staff-detail.png) | [Before](before/375/staff-staff-detail.png) · [After](after/375/staff-staff-detail.png) |
| Workspace detail | `/admin/workspace/details/:id` | [Before](before/1280/staff-workspace-detail.png) · [After](after/1280/staff-workspace-detail.png) | [Before](before/375/staff-workspace-detail.png) · [After](after/375/staff-workspace-detail.png) |
| Membership detail | `/admin/membership/details/:id` | [Before](before/1280/staff-membership-detail.png) · [After](after/1280/staff-membership-detail.png) | [Before](before/375/staff-membership-detail.png) · [After](after/375/staff-membership-detail.png) |
| API key detail | `/admin/api-key/details/:id` | [Before](before/1280/staff-key-detail.png) · [After](after/1280/staff-key-detail.png) | [Before](before/375/staff-key-detail.png) · [After](after/375/staff-key-detail.png) |
| Invite detail | `/admin/workspace-invite/details/:id` | [Before](before/1280/staff-invite-detail.png) · [After](after/1280/staff-invite-detail.png) | [Before](before/375/staff-invite-detail.png) · [After](after/375/staff-invite-detail.png) |
| Audit entry detail | `/admin/admin-action/details/:id` | [Before](before/1280/staff-audit-detail.png) · [After](after/1280/staff-audit-detail.png) | [Before](before/375/staff-audit-detail.png) · [After](after/375/staff-audit-detail.png) |

## Staff forms and confirmations

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| Create staff account | `/admin/admin-user/create` | [Before](before/1280/staff-create.png) · [After](after/1280/staff-create.png) | [Before](before/375/staff-create.png) · [After](after/375/staff-create.png) |
| Edit user | `/admin/user/edit/:id` | [Before](before/1280/staff-user-edit.png) · [After](after/1280/staff-user-edit.png) | [Before](before/375/staff-user-edit.png) · [After](after/375/staff-user-edit.png) |
| Edit staff account | `/admin/admin-user/edit/:id` | [Before](before/1280/staff-staff-edit.png) · [After](after/1280/staff-staff-edit.png) | [Before](before/375/staff-staff-edit.png) · [After](after/375/staff-staff-edit.png) |
| Edit workspace | `/admin/workspace/edit/:id` | [Before](before/1280/staff-workspace-edit.png) · [After](after/1280/staff-workspace-edit.png) | [Before](before/375/staff-workspace-edit.png) · [After](after/375/staff-workspace-edit.png) |
| Edit membership | `/admin/membership/edit/:id` | [Before](before/1280/staff-membership-edit.png) · [After](after/1280/staff-membership-edit.png) | [Before](before/375/staff-membership-edit.png) · [After](after/375/staff-membership-edit.png) |
| Edit API key | `/admin/api-key/edit/:id` | [Before](before/1280/staff-key-edit.png) · [After](after/1280/staff-key-edit.png) | [Before](before/375/staff-key-edit.png) · [After](after/375/staff-key-edit.png) |
| Delete membership confirmation | `/admin/membership/details/:id` | [Before](before/1280/staff-membership-delete.png) · [After](after/1280/staff-membership-delete.png) | [Before](before/375/staff-membership-delete.png) · [After](after/375/staff-membership-delete.png) |
| Confirm bypass for every account | `/admin/limit-bypass` | [Before](before/1280/staff-limit-confirm.png) · [After](after/1280/staff-limit-confirm.png) | [Before](before/375/staff-limit-confirm.png) · [After](after/375/staff-limit-confirm.png) |

## Operations

| View | Route | 1280 px | 375 px |
| --- | --- | --- | --- |
| Plan moves | `/admin/plan-moves` | [Before](before/1280/staff-plans.png) · [After](after/1280/staff-plans.png) | [Before](before/375/staff-plans.png) · [After](after/375/staff-plans.png) |
| Account trash | `/admin/account-trash` | [Before](before/1280/staff-account-trash.png) · [After](after/1280/staff-account-trash.png) | [Before](before/375/staff-account-trash.png) · [After](after/375/staff-account-trash.png) |
| Unused keys | `/admin/janitor?section=keys` | [Before](before/1280/staff-keys-cleanup.png) · [After](after/1280/staff-keys-cleanup.png) | [Before](before/375/staff-keys-cleanup.png) · [After](after/375/staff-keys-cleanup.png) |
| Server usage | `/admin/usage` | [Before](before/1280/staff-usage.png) · [After](after/1280/staff-usage.png) | [Before](before/375/staff-usage.png) · [After](after/375/staff-usage.png) |
