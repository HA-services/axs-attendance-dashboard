# AXSync Attendance Dashboard: Technical Guide

Module `axs_attendance_dashboard`, version 1.0.0, license OPL-1. Depends on `hr_attendance` and `hr_holidays`.

## Structure

| Part | Content |
|---|---|
| `models/engine.py` | `axa.attendance.engine` (abstract): scope, periods, schedules, holidays, time off, attendances, day statuses and summaries |
| `models/dashboard.py` | `axa.dashboard` (abstract): the RPC methods of the dashboard and the actions (approve, refuse, delete, open lists, add attendance defaults) |
| `models/res_company.py`, `res_config_settings.py` | Grace periods, default working hours and days, refresh, monthly email settings |
| `wizard/report_wizard.py` | `axa.report.wizard`: Excel (xlsxwriter) and PDF report |
| `wizard/mail_wizard.py` | `axa.mail.wizard`: summary emails and the monthly cron |
| `wizard/attendance_wizard.py` | `axa.attendance.wizard`: Add Attendance in the employee's time zone |
| `report/` | `report.axs_attendance_dashboard.report_attendance_summary`, QWeb templates of the PDF and of the email |
| `static/src/` | Owl client action `axs_attendance_dashboard.dashboard` (one component, SVG and CSS charts), SCSS |

## Engine

`_days(employees, date_from, date_to)` returns `{employee_id: {date: day}}`. It runs one query each for
attendances, approved time off and public holidays, and one call to `resource.calendar._attendance_intervals_batch`
per working schedule. Days are computed in the time zone Odoo uses for the schedule: the resource time zone up to
Odoo 19, `hr.employee._get_tz()` on Odoo 20.

A day holds: `status`, `scheduled` hours, `start` and `end` (local, empty for flexible schedules), `worked`,
`check_in`, `check_out`, `late` and `early` minutes, `overtime`, `leave`, `leave_partial`, `holiday`, `open`,
`missing_out`, `attendances` (id, times, hours).

Rules:
- worked hours: check-out minus check-in, minus the overlap with the gaps between the scheduled intervals of the day;
  for an open attendance of today, up to now; an open attendance of an earlier day counts 0 and sets `missing_out`;
- late: first check-in after start plus `axa_late_grace`; early: last check-out before end minus
  `axa_early_grace`; not measured with time off or flexible schedules;
- overtime: worked minus (scheduled minus time off hours), 0 on holidays' expected hours;
- holiday: `resource.calendar.leaves` without resource, of the company or without company, of the employee's
  schedule or without schedule, overlapping the scheduled intervals;
- time off: `hr.leave` in state `validate`, overlapping the scheduled intervals; partial when it covers less than
  the scheduled hours;
- flexible schedules (`flexible_hours` up to Odoo 19, `calendar_type` undefined on Odoo 20): `hours_per_day`
  expected on the default working days, no start or end;
- duration-based attendance lines (hours without times, Odoo 19 and 20): hours expected, no start, end or breaks;
- employees without schedule: company default start, hours and weekdays.

`_summary(days)` gives working days, expected days, present (all and expected), absent, leave, holiday and off days,
late count and minutes, early count, missing check-outs, worked and overtime hours and the attendance rate.

## Scope

`_allowed_employees()` returns, with superuser rights, the employees of `env.companies`:
- all of them for `hr_attendance.group_hr_attendance_manager` and `hr.group_hr_manager`;
- otherwise the user's employees, the employees of their departments (child_of), of the departments they manage and,
  when the field exists, those with `attendance_manager_id` = user.

Every RPC method starts from this set. `_check_employees(ids)` filters ids sent by the browser before any action.
The PDF report re-scopes `employee_ids` from the report data unless it runs in superuser mode (emails and cron).

## RPC methods (`axa.dashboard`)

| Method | Returns |
|---|---|
| `get_filters()` | companies, departments, employees (with department path), months, years, today, access flags, refresh, week start, labels |
| `get_today(filters)` | KPIs, rows, recent events, missing check-outs |
| `get_calendar(filters, employee_id)` | employee, weeks of 7 days, month summary, rights |
| `get_overview(filters)` | KPIs, trend, daily, weekly, departments, top, rows |
| `get_leaves(filters)` | KPIs, pending, approved, upcoming, types, holidays |
| `approve_leave(id)`, `refuse_leave(id)` | new state; with the user's rights |
| `delete_attendance(id)` | True; with the user's rights |
| `open_employees(ids)`, `open_attendances(employee_id, day)` | window actions |
| `new_attendance_values(employee_id, day)` | context for the Add Attendance wizard |

Filters: `company_id`, `department_id` (with sub-departments), `employee_id`, `month`, `year`.

## Client action

One Owl component with `useState` (`proxy` and `useProps` on Odoo 20, applied in the 20.0 branch). Timers: a 30
second tick for live hours and the refresh of the Today tab (`axa_refresh_seconds`, skipped when the page is hidden),
both cleared on unmount. Charts are SVG polylines, a stroke-dasharray donut and CSS bars; no chart library.
Confirmation uses `ConfirmationDialog`; forms open as dialogs with a reload on close.

## Reports and emails

- Excel: xlsxwriter, sheets Summary and Daily Details, frozen headers and filters.
- PDF: `ir.actions.report` on `hr.employee` with data (employee ids, dates, details), A4 landscape paper format;
  printed with `config=False` so the layout assistant does not interrupt.
- Emails: QWeb template `mail_attendance_summary` rendered per employee into `mail.mail` (auto delete), with the PDF
  as attachment when chosen. Cron `cron_monthly_summaries` monthly.

## Version differences handled in the branches

| Area | 16 | 17 | 18 | 19 | 20 |
|---|---|---|---|---|---|
| Owl templates | `owl="1"` | Owl 2 | Owl 2 | Owl 2 | Owl 3 (`proxy`, `useProps`) |
| Icons | Font Awesome | Font Awesome | Font Awesome | Font Awesome | Material Symbols |
| Settings layout | `app_settings_block` | `app` blocks | `app` blocks | `app` blocks | `app` blocks |
| Visibility in views | `attrs` | expressions | expressions | expressions | expressions |
| Cron | `numbercall` | `numbercall` | no | no | no |
| Schedule API | `resources=` | `resources=` | `resources=` | `resources=` | `resources_per_tz=` |
| Time off type field | `holiday_status_id` | same | same | same | `work_entry_type_id` |
| Calendar time zone | resource | resource | resource | resource | employee (version) |
| Action groups | `groups_id` | same | same | `group_ids` | `group_ids` |
| Access rights | `ir.model.access` | same | same | same | `ir.access` |
| Report file field | yes | yes | yes | yes | removed |

## Tests

`tests/test_attendance_dashboard.py`, tag `axs_attendance_dashboard`, 19 tests: day statuses (on time, late, early,
absent, two attendances, day off worked, holiday, time off), summary, grace and default schedule, holiday of another
schedule and half-day time off, today with open and forgotten attendances, filters and department scope, access on
actions, calendar and Add Attendance (time zones), overview, leaves (approve, refuse, refused access), flexible
schedules, hours without set times, the Not Yet In status, Excel, PDF values and their scope, summary emails and access, monthly cron with PDF, settings and menus,
150 employees.

    odoo-bin -d <db> -u axs_attendance_dashboard --test-tags axs_attendance_dashboard --stop-after-init
