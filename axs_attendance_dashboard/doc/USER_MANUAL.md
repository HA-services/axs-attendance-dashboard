# AXSync Attendance Dashboard: User Manual

Version 1.0.0, for Odoo 16, 17, 18, 19 and 20. Published by AXSync (https://axsync.com).

## 1. Product introduction

Attendance records tell you a lot, but only if someone reads them. In standard Odoo, finding out who is late today,
who has not checked out since Friday or how a department did last month means building filters and exporting lists.

AXSync Attendance Dashboard puts that picture on one screen. It reads the attendances, working schedules, time off
and public holidays you already have in Odoo and shows, for today and for any month, who was present, late, absent or
on leave, how many hours were worked and how much overtime was done. Team leads see their own department; HR and
attendance administrators see everyone.

## 2. Product overview

The dashboard opens from **Attendances > Attendance Dashboard** and has four tabs:

| Tab | What it shows |
|---|---|
| Today | Live status of every employee: present, late, absent, on leave, not yet in, checked in now, off today; check-in and check-out times, live working hours, recent activity, attendances without check-out |
| Attendance Calendar | One employee's month: the status of every day, check-in and check-out, worked hours, late and early marks, time off and holidays; view, edit, add and delete attendances |
| Overview | The month in numbers and charts: working days, attendance rate, late check-ins, early departures, absences, worked hours, overtime, attendance trend, department rates, daily and weekly hours, top employees, employee table |
| Leaves | Pending time off requests with approve and refuse, approved time off, time off types, the next 14 days, public holidays and weekend days |

Filters for company, department, employee, month and year apply to every tab. Two buttons create the **Excel / PDF
Report** and **Send Summaries** by email.

![Today](../axs_attendance_dashboard/static/description/screenshots/01_today.png)

## 3. Main benefits

- See at 9:15 who is not in yet, who is late and who is on leave, without opening a single list.
- Spot forgotten check-outs before they distort the month's hours.
- Correct attendances from the calendar: open, edit, add or delete a record on the day it belongs to.
- Measure attendance against each employee's own working schedule, with grace periods you choose.
- Approve or refuse time off where you see its effect on the team.
- Send every employee a clear monthly summary, by hand or automatically on the first of the month.

## 4. Complete feature list

**Today**
- KPIs: employees, present, late, absent, on leave, not yet in, checked in now, off today.
- Click a KPI to filter the list; search by name, job or department; open the result as an employee list.
- Employee list with status, schedule, check-in, check-out, worked hours (live for employees checked in) and lateness.
- Recent activity: the latest check-ins and check-outs of the day.
- Attendances without check-out from previous days, with an alert.
- Automatic refresh (configurable).

**Attendance Calendar**
- Monthly grid per employee, weeks starting on the first day of the week of the user's language.
- Each day: status color, check-in and check-out, worked hours, late, early or missing check-out tag, time off or
  holiday name.
- Month summary: working days, present, absent, leave days, late check-ins, early departures, worked hours, overtime,
  attendance rate.
- Day panel: schedule, worked hours, overtime, time off, holiday, attendances with edit and delete, add attendance,
  open in list.

**Overview**
- KPIs: employees, working days, attendance rate, late check-ins, early departures, absences, worked hours, overtime.
- Attendance trend (present against expected, per day), department attendance rate, daily working hours, weekly
  working hours, top 5 employees, employee table sortable by name, rate, hours, late check-ins, absences or overtime.

**Leaves**
- KPIs: pending requests, approved this month, on leave today, days of time off, public holidays, weekend days.
- Pending requests with Approve and Refuse; approved time off of the month; time off types chart; next 14 days;
  public holidays.

**Reports and emails**
- Excel report: summary sheet and daily details sheet.
- PDF report: summary table and, optionally, a page of daily details per employee.
- Summary emails to selected employees, with or without the PDF; automatic monthly emails.

**Configuration and access**
- Late and early departure grace periods, default working hours and working days, dashboard refresh, monthly emails.
- Department-based access for team leads; full access for administrators; Odoo's own rights for editing
  attendances and approving time off.

## 5. Detailed explanation of every feature

### 5.1 Day statuses

Every employee gets one status per day, in the time zone of the employee's working schedule:

| Status | Meaning |
|---|---|
| Present | At least one attendance started that day |
| Holiday | A public holiday of the company or of the employee's working schedule covers the scheduled hours |
| On Leave | Approved time off covers the scheduled hours |
| Absent | A scheduled working day without attendance, holiday or full-day time off (today: once the start time plus the late grace has passed) |
| Not Yet In | Today, before the scheduled start plus the late grace |
| Scheduled | A working day in the future |
| Day Off | No working hours scheduled (weekend or day off) |

Half-day time off is shown on the day; if the employee also worked, the day is Present.

### 5.2 Late check-ins and early departures

A check-in is **late** when the first check-in of the day is later than the scheduled start plus the **late grace**.
A departure is **early** when the last check-out is earlier than the scheduled end minus the **early departure
grace**. Both use the employee's working schedule for that day. They are not counted on days with time off, nor
for flexible schedules and working hours set without times (Odoo 19 and 20), which have no fixed start or end.

*Example:* schedule 09:00 to 18:00, late grace 10 minutes. A check-in at 09:08 is on time, 09:21 is late by 21
minutes.

### 5.3 Worked hours and overtime

Worked hours are the time between check-in and check-out, without the breaks of the working schedule (for example
13:00 to 14:00 when the schedule has a morning and an afternoon). For an employee checked in now, the hours grow while
the dashboard is open.

Overtime is the time worked beyond the expected hours of the day: the scheduled hours, less time off. All hours
worked on a day off or a public holiday are overtime.

### 5.4 Attendance rate and working days

The attendance rate is the number of present working days divided by the expected days: scheduled working days up
to today, without public holidays and full-day time off. **Working Days** in the Overview is the number of scheduled
working days in the month (without public holidays) shared by most employees.

### 5.5 Today tab

**Where:** Attendances > Attendance Dashboard, Today.

**How to use:** click a KPI card to show only those employees (click it again, or the x on the filter label, to show
everyone). Type in the search box to find an employee, a job or a department. **Open List** opens the employees shown
as a standard list. Click a name to open the employee's attendance calendar.

**Result:** each row shows the status, the schedule of the day, the first check-in, the last check-out or "Working"
for employees checked in now, the worked hours and the lateness.

**Attendances without check-out:** when an attendance from a previous day has no check-out, an alert shows the
number, and the side panel lists the employees with the check-in time. Correct them from the calendar.

![Filters](../axs_attendance_dashboard/static/description/screenshots/02_filters.png)

**Common problems:** an employee shows Absent although present: check that the check-in was recorded on the right
employee and that the attendance started today in the employee's time zone.

### 5.6 Attendance Calendar

**Where:** Attendance Calendar tab, or click an employee's name anywhere on the dashboard.

**How to use:** choose the employee in the list at the top right (the employee filter does the same). Click a day to
open the day panel. In the panel:

- the pencil opens the attendance for editing;
- the bin deletes it after confirmation;
- **Add Attendance** creates an attendance with the scheduled hours of the day proposed, in the employee's time zone;
- **Open in List** shows that day's attendances in the standard list.

**Result:** the calendar and the month summary are updated when you close the form.

![Calendar](../axs_attendance_dashboard/static/description/screenshots/03_calendar.png)

![Edit attendance](../axs_attendance_dashboard/static/description/screenshots/04_edit_attendance.png)

![Add attendance](../axs_attendance_dashboard/static/description/screenshots/04b_add_attendance.png)

**Common problems:** the edit, delete or add buttons are missing: your Odoo rights do not allow you to change
attendances. Ask an attendance administrator.

### 5.7 Overview

**Where:** Overview tab.

**How to use:** choose the month with the arrows or the month and year filters, and a company, department or
employee if needed. Hover the points of the trend and the daily bars for the exact values. Sort the employee table
with the list at its top right. Click a name to open the employee's calendar.

![Overview](../axs_attendance_dashboard/static/description/screenshots/05_overview.png)

![Hours and top employees](../axs_attendance_dashboard/static/description/screenshots/06_overview_hours.png)

**Top employees** are ranked by attendance rate, then by the fewest late check-ins, then by worked hours, among the
employees with at least one expected day.

### 5.8 Leaves

**Where:** Leaves tab.

**How to use:** **Approve** or **Refuse** a pending request. Click an employee's name to open the request. The
buttons are shown to Time Off officers and to the employee's time off approver; Odoo's own approval rules decide
(for example a second approval when the time off type requires it).

**Result:** the request moves to the approved list (or disappears when refused), and the calendar and the KPIs take
it into account.

![Leaves](../axs_attendance_dashboard/static/description/screenshots/07_leaves.png)

The time off types chart shows the days of approved time off falling in the month, by type. Public holidays are those
of the company and of the working schedules of the employees shown. Weekend days are the days of the month outside
the default working days of the company.

### 5.9 Excel and PDF reports

**Where:** **Excel / PDF Report** on the dashboard, or Attendances > Attendance Report.

**How to use:** check the period (the dashboard month is proposed), choose a department or employees if needed, keep
or clear **Daily Details**, and click **Excel Report** or **PDF Report**.

**Result:** the Excel file has a Summary sheet (one line per employee: working days, expected days, present, absent,
leave days, holidays, late check-ins and minutes, early departures, missing check-outs, worked hours, overtime,
attendance rate) and, with daily details, a Daily Details sheet (one line per employee and day). The PDF has the
summary table and, with daily details, one page per employee.

![Report](../axs_attendance_dashboard/static/description/screenshots/08_report_wizard.png)

![PDF report](../axs_attendance_dashboard/static/description/screenshots/09_pdf_report.png)

A report covers at most one year and only the employees you can see on the dashboard.

### 5.10 Summary emails

**Where:** **Send Summaries** on the dashboard (attendance and HR administrators).

**How to use:** choose the month and year and the employees (those of the dashboard filters are proposed), keep or
clear **Attach PDF**, and click **Send**.

**Result:** each employee with a work email receives a summary of the month (working days, present, absent, time off,
holidays, late check-ins, early departures, hours, overtime, attendance rate), with the PDF of the month when
attached. Employees without a work email are skipped and counted. The emails go through Odoo's outgoing mail queue.

![Send summaries](../axs_attendance_dashboard/static/description/screenshots/10_send_summaries.png)

**Monthly emails:** with **Monthly Summary Emails** turned on in the settings, Odoo sends last month's summary to every
employee with a work email on the first day of each month.

## 6. AXSync exclusive enhancements

- Lateness and early departures measured against each employee's own working schedule, day by day, with the breaks
  of the schedule left out of the worked hours.
- "Not yet in" status, so the morning count does not mark people absent before their start time.
- Live working hours for employees checked in, and automatic refresh of the Today tab.
- Attendances without check-out from previous days, with alert and list.
- Add Attendance from the calendar with the scheduled hours proposed, in the employee's time zone.
- Weekly working hours, attendance trend against expected attendance, sortable employee table.
- Next 14 days of approved time off and the list of public holidays of the month.
- Excel report with a daily details sheet; PDF with a page per employee.
- Automatic monthly summary emails with the PDF attached.
- Flexible schedules and working hours without set times supported: hours expected, no lateness.

## 7. System requirements

- Odoo 16, 17, 18, 19 or 20.
- Odoo apps: Attendances and Time Off (installed automatically).
- For PDF reports: the wkhtmltopdf version recommended by Odoo.
- For emails: an outgoing mail server configured in Odoo.

## 8. Installation instructions

1. Copy the folder `axs_attendance_dashboard` into the addons path of your Odoo server.
2. Restart Odoo, activate the developer mode and click **Update Apps List** in Apps.
3. Search for **AXSync Attendance Dashboard** and click **Activate** (or **Install**).
4. Open **Attendances > Attendance Dashboard**.

On Odoo.sh, add the module to your repository branch and push; Odoo.sh installs it on the next build when the module
is in the list of modules to install, or install it from Apps.

## 9. Step-by-step configuration

1. **Working schedules:** check that each employee has the right working schedule (Employees > employee > Work
   Information). The dashboard measures attendance against it.
2. **Public holidays:** add them in Time Off > Configuration > Public Holidays (or in the working schedule's time
   off on Odoo versions without that menu).
3. **Grace periods:** Attendances > Configuration > Settings, Attendance Dashboard: Late after (minutes) and Early
   before (minutes).
4. **Default working hours:** start time, hours per day and working days for employees without a working schedule.
5. **Dashboard refresh:** seconds between automatic reloads of the Today tab (0 to turn off, at least 10).
6. **Monthly Summary Emails:** turn on to send last month's summary on the first of each month; choose whether the
   PDF is attached.
7. **Team leads:** set the department manager, or the employee's attendance approver, so team leads see their team.

![Settings](../axs_attendance_dashboard/static/description/screenshots/11_settings.png)

## 10. Complete user manual

**Morning check (team lead):** open the dashboard at the start of the day. Click **Late** to see who came in after
the grace period, **Not Yet In** for those whose start time has not passed, and **Absent** for scheduled employees
who did not check in. Click a name to see the employee's month.

**End of month (HR):** choose the month in the Overview. Check the attendance rate, the absences and the overtime,
then the employee table sorted by late check-ins. Open the calendar of employees with missing check-outs and correct
them. Create the Excel report for payroll and send the summaries.

**Correcting an attendance:** Attendance Calendar, choose the employee, click the day, click the pencil, fix the
times and save. To record a forgotten day, click the day and **Add Attendance**.

**Time off approvals:** Leaves tab, read the pending requests with their dates and reason, and approve or refuse.

## 11. Administrator guide

**Who sees what:**

| User | Dashboard data |
|---|---|
| Attendances Administrator, Employees Administrator | All employees of the companies selected in the company switcher |
| Other users who can open Attendances | Their own employee, the employees of their department and its sub-departments, of the departments they manage and, where Odoo has the field, the employees whose attendances they approve |

The **Attendance Dashboard** menu is shown to the users who see the Attendances app. **Send Summaries** and the
monthly emails are for attendance and HR administrators. Editing, adding and deleting attendances use Odoo's
attendance rights; approving and refusing use Odoo's time off rules. The report wizard is available to all internal
users and only contains their dashboard employees.

**Scheduled action:** "Attendance Dashboard: monthly summary emails" runs monthly; it only sends for companies with
Monthly Summary Emails turned on.

## 12. Real-world usage examples

- A logistics company with a 09:00 start and a 10-minute grace sees at 09:15 that four warehouse employees are late
  and one is absent, and calls the absent one before the first truck leaves.
- An HR manager finds three attendances without check-out from last week in the alert, opens each employee's
  calendar and sets the check-out times before running payroll.
- A sales manager approves two time off requests from the Leaves tab after checking the next 14 days.
- A finance team sends the December summary to every employee on 1 January automatically, with the PDF attached.

## 13. Practical workflows

| Workflow | Steps |
|---|---|
| Daily attendance check | Today tab, click KPI, review list, click name for details |
| Fix a forgotten check-out | Alert, View employees or click the employee, calendar day, pencil, set check-out, save |
| Record a missing day | Calendar, click the day, Add Attendance, adjust times, Add Attendance |
| Month review | Overview, month filter, sort table, open calendars |
| Payroll export | Excel / PDF Report, period, Excel Report |
| Monthly communication | Send Summaries, month, employees, Send (or turn on Monthly Summary Emails) |

## 14. Security and permissions

- The data on the dashboard is limited on the server to the user's scope (section 11), whatever the filters sent by
  the browser. Actions on attendances, time off, reports and emails check the scope again.
- Attendances are edited, created and deleted with the user's own Odoo rights. Time off is approved and refused with
  the user's own rights, so Odoo's approval rules apply.
- Summary emails can only be sent by attendance and HR administrators.
- The module adds no external connection, key or password.

## 15. Performance considerations

The dashboard reads all the data of the period in a few queries (attendances, time off, holidays and schedules per
working schedule) and computes the days in memory. In our tests, the Overview of a month for 500 employees (about
10,000 attendances) was computed in under one second, an employee calendar in a few hundredths of a second and the
Excel report with daily details for the 500 employees in under two seconds. The Today tab only reads three days. Reports and emails for large teams
take longer when the PDF is included, because each PDF is rendered by wkhtmltopdf.

## 16. Troubleshooting

| Problem | Solution |
|---|---|
| The menu is missing | The user cannot see the Attendances app; give the attendance rights needed in your Odoo version |
| "My department" badge and few employees | The user is not an administrator; see section 11 |
| A team lead sees nobody | Link the user to an employee with a department, or set the user as department manager |
| Everyone is Absent on a holiday | Add the public holiday in Odoo; it must cover the day in the employees' time zone |
| Times look shifted by some hours | Check the time zone of the employee and of the working schedule |
| No lateness counted | The employee has a flexible schedule, time off that day, or the grace period is large |
| PDF is empty or fails | Install the wkhtmltopdf version recommended by Odoo |
| Emails do not arrive | Configure an outgoing mail server; check Settings > Technical > Emails |
| Approve shows an error | Odoo's time off rules do not allow you to approve this request |

## 17. Frequently asked questions

**Does the dashboard change my attendance data?**
Only when you edit, add or delete an attendance or approve or refuse time off. Viewing and reports never change data.

**Which working schedule is used?**
The working schedule of the employee. Employees without one use the default working hours of the settings.

**Are lunch breaks counted as worked time?**
No. The breaks between the periods of the working schedule are left out of the worked hours.

**How is overtime calculated?**
Hours worked beyond the scheduled hours of the day, less time off. Hours on days off and public holidays are all
overtime.

**Can team leads see other departments?**
No. They see their own department and sub-departments, the departments they manage and the employees whose
attendances they approve.

**Can an employee see colleagues' attendance?**
Only users who can open the Attendances app see the dashboard, and they only see employees in their scope.

**Are half days of time off supported?**
Yes. The day shows the time off; when the employee also worked, it counts as present and the lateness is not
measured.

**What happens to an attendance without check-out?**
It is listed as missing a check-out and counts no hours until it is completed.

**Can I export the data for payroll?**
Yes, with the Excel report: a summary sheet and a sheet with one line per employee and day.

**When are the monthly emails sent?**
On the first day of each month, for the previous month, to every employee with a work email of the companies that
turned the option on.

**Does it work with several companies?**
Yes. The dashboard uses the companies selected in the company switcher and has a company filter; settings are per
company.

**Does it support kiosk and mobile check-ins?**
Yes. Every attendance recorded in Odoo is used, whatever the way it was recorded.

**Which languages are available?**
The module is in English and includes a translation template (`i18n/axs_attendance_dashboard.pot`) to translate it
with Odoo's translation tools.

## 18. Supported versions

Odoo 16.0, 17.0, 18.0, 19.0 and 20.0, each with its own package.

## 19. Version-specific limitations

- **Odoo 16:** every employee has a working schedule (Odoo requires it), so the default working hours are not used.
- **Odoo 19:** Odoo cannot record attendances for employees without a working schedule.
- **Odoo 20:** time off types are Odoo's time types; time off created by a time off officer is approved at once by
  Odoo, so it does not appear in pending requests; the employee's time zone is taken from the employee's current
  record.
- On every version the dashboard computes worked hours without the schedule breaks, so they can differ from Odoo's
  own worked hours column where Odoo does not deduct breaks.
- Schedules changing during the month use the employee's current working schedule.

## 20. Technical information

Technical name `axs_attendance_dashboard`, license OPL-1, depends on Attendances and Time Off. See `TECHNICAL.md`.

## 21. Release notes

**1.0.0:** first release for Odoo 16 to 20.

## 22. Support

AXSync provides support for installation, configuration and defects: hunain@axsync.com, https://axsync.com.
