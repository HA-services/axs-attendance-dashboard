/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const MODEL = "axa.dashboard";
const TABS = ["today", "calendar", "overview", "leaves"];
const TREND_W = 640;
const TREND_H = 180;
const DONUT_COLORS = ["#0ea5a4", "#6366f1", "#f59e0b", "#ef4444", "#10b981", "#8b5cf6", "#ec4899", "#64748b"];

export class AxaAttendanceDashboard extends Component {
    static template = "axs_attendance_dashboard.Dashboard";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.state = proxy({
            loading: true, busy: false, tab: "today", meta: null,
            filters: { company_id: false, department_id: false, employee_id: false, month: false, year: false },
            today: null, calendar: null, overview: null, leaves: null,
            search: "", statusFilter: "", calendarEmployee: false, selectedDay: null, loadedAt: Date.now(),
            now: Date.now(), employeeSort: "name",
        });
        this.tickTimer = null;
        this.refreshTimer = null;
        onWillStart(async () => {
            const meta = await this.orm.call(MODEL, "get_filters", []);
            this.state.meta = meta;
            this.state.filters.month = meta.month;
            this.state.filters.year = meta.year;
            this.state.calendarEmployee = meta.self_employee || false;
            await this.loadTab();
            this.state.loading = false;
        });
        onMounted(() => {
            this.tickTimer = setInterval(() => {
                this.state.now = Date.now();
            }, 30000);
            const seconds = (this.state.meta && this.state.meta.refresh) || 0;
            if (seconds) {
                this.refreshTimer = setInterval(() => {
                    if (this.state.tab === "today" && !this.state.busy && !document.hidden) {
                        this.loadTab(true);
                    }
                }, seconds * 1000);
            }
        });
        onWillUnmount(() => {
            clearInterval(this.tickTimer);
            clearInterval(this.refreshTimer);
        });
    }

    // ------------------------------------------------------------------ loading

    get filterArgs() {
        return Object.assign({}, this.state.filters);
    }

    async loadTab(silent = false) {
        const tab = this.state.tab;
        if (!silent) {
            this.state.busy = true;
        }
        try {
            if (tab === "today") {
                this.state.today = await this.orm.call(MODEL, "get_today", [this.filterArgs]);
                this.state.loadedAt = Date.now();
                this.state.now = Date.now();
            } else if (tab === "calendar") {
                const data = await this.orm.call(MODEL, "get_calendar", [this.filterArgs, this.state.calendarEmployee]);
                this.state.calendar = data;
                if (data.employee) {
                    this.state.calendarEmployee = data.employee.id;
                }
                if (this.state.selectedDay) {
                    this.state.selectedDay = this.findDay(this.state.selectedDay.date);
                }
            } else if (tab === "overview") {
                this.state.overview = await this.orm.call(MODEL, "get_overview", [this.filterArgs]);
            } else if (tab === "leaves") {
                this.state.leaves = await this.orm.call(MODEL, "get_leaves", [this.filterArgs]);
            }
        } finally {
            this.state.busy = false;
        }
    }

    async switchTab(tab) {
        if (!TABS.includes(tab)) {
            return;
        }
        this.state.tab = tab;
        this.state.selectedDay = null;
        await this.loadTab();
    }

    async onFilterChange(name, ev) {
        const value = ev.target.value;
        this.state.filters[name] = value ? parseInt(value, 10) : false;
        if (name === "employee_id" && value) {
            this.state.calendarEmployee = parseInt(value, 10);
        }
        if (name === "department_id" || name === "company_id") {
            this.state.filters.employee_id = false;
        }
        this.state.selectedDay = null;
        await this.loadTab();
    }

    async shiftMonth(step) {
        let month = this.state.filters.month + step;
        let year = this.state.filters.year;
        if (month < 1) {
            month = 12;
            year -= 1;
        } else if (month > 12) {
            month = 1;
            year += 1;
        }
        this.state.filters.month = month;
        this.state.filters.year = year;
        this.state.selectedDay = null;
        await this.loadTab();
    }

    async resetFilters() {
        const meta = this.state.meta;
        Object.assign(this.state.filters, {
            company_id: false, department_id: false, employee_id: false, month: meta.month, year: meta.year,
        });
        this.state.search = "";
        this.state.statusFilter = "";
        await this.loadTab();
    }

    get employeeOptions() {
        const filters = this.state.filters;
        return this.state.meta.employees.filter((e) =>
            (!filters.company_id || e.company_id === filters.company_id)
            && (!filters.department_id || e.departments.includes(filters.department_id))
        );
    }

    get periodLabel() {
        const meta = this.state.meta;
        const month = meta.months.find((m) => m.id === this.state.filters.month);
        return `${month ? month.name : ""} ${this.state.filters.year}`;
    }

    // ------------------------------------------------------------------ formatting

    hours(value) {
        const total = Math.max(0, Math.round((value || 0) * 60));
        const h = Math.floor(total / 60);
        const m = total % 60;
        return `${h}:${String(m).padStart(2, "0")}`;
    }

    minutes(value) {
        if (!value) {
            return "";
        }
        const h = Math.floor(value / 60);
        return h ? `${h}h ${String(value % 60).padStart(2, "0")}m` : `${value}m`;
    }

    rate(value) {
        return value === null || value === undefined ? "-" : `${value.toFixed(1)} %`;
    }

    label(status) {
        return (this.state.meta.labels || {})[status] || status;
    }

    dateLabel(value) {
        if (!value) {
            return "";
        }
        const [y, m, d] = value.split("-").map((x) => parseInt(x, 10));
        return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "short" });
    }

    longDate(value) {
        const [y, m, d] = value.split("-").map((x) => parseInt(x, 10));
        return new Date(y, m - 1, d).toLocaleDateString(undefined, {
            weekday: "long", day: "numeric", month: "long", year: "numeric",
        });
    }

    utcTime(value) {
        if (!value) {
            return "";
        }
        const stamp = new Date(value.replace(" ", "T") + "Z");
        return stamp.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    }

    liveWorked(row) {
        if (!row.open) {
            return row.worked;
        }
        return row.worked + Math.max(0, this.state.now - this.state.loadedAt) / 3600000;
    }

    initials(name) {
        return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("");
    }

    // ------------------------------------------------------------------ today

    get todayRows() {
        const data = this.state.today;
        if (!data) {
            return [];
        }
        const search = this.state.search.trim().toLowerCase();
        const filter = this.state.statusFilter;
        return data.rows.filter((row) => {
            if (filter === "late" && !row.late) {
                return false;
            }
            if (filter === "checked_in" && !row.open) {
                return false;
            }
            if (filter && !["late", "checked_in", "total"].includes(filter) && row.status !== filter) {
                return false;
            }
            if (search && !`${row.name} ${row.department} ${row.job}`.toLowerCase().includes(search)) {
                return false;
            }
            return true;
        });
    }

    setStatusFilter(key) {
        this.state.statusFilter = this.state.statusFilter === key || key === "total" ? "" : key;
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
    }

    async openEmployeeList() {
        const rows = this.todayRows;
        const action = await this.orm.call(MODEL, "open_employees", [rows.map((r) => r.id), _t("Employees")]);
        this.actionService.doAction(action);
    }

    async openMissing() {
        const ids = this.state.today.missing.map((m) => m.employee_id);
        const action = await this.orm.call(MODEL, "open_employees", [ids, _t("Missing Check-outs")]);
        this.actionService.doAction(action);
    }

    async openEmployeeCalendar(employeeId) {
        this.state.calendarEmployee = employeeId;
        await this.switchTab("calendar");
    }

    // ------------------------------------------------------------------ calendar

    async onCalendarEmployee(ev) {
        this.state.calendarEmployee = ev.target.value ? parseInt(ev.target.value, 10) : false;
        this.state.selectedDay = null;
        await this.loadTab();
    }

    findDay(dateString) {
        const cal = this.state.calendar;
        if (!cal) {
            return null;
        }
        for (const week of cal.weeks) {
            for (const cell of week) {
                if (cell.date === dateString) {
                    return cell;
                }
            }
        }
        return null;
    }

    selectDay(cell) {
        this.state.selectedDay = this.state.selectedDay && this.state.selectedDay.date === cell.date ? null : cell;
    }

    get weekdayHeaders() {
        const meta = this.state.meta;
        const start = meta.week_start || 0;
        return [0, 1, 2, 3, 4, 5, 6].map((i) => meta.weekdays[(start + i) % 7]);
    }

    reloadAfterDialog() {
        return { onClose: () => this.loadTab() };
    }

    editAttendance(id) {
        this.actionService.doAction({
            type: "ir.actions.act_window", res_model: "hr.attendance", res_id: id,
            views: [[false, "form"]], target: "new", name: _t("Attendance"),
        }, this.reloadAfterDialog());
    }

    async addAttendance(day) {
        const context = await this.orm.call(MODEL, "new_attendance_values", [this.state.calendar.employee.id, day.date]);
        this.actionService.doAction("axs_attendance_dashboard.action_axa_attendance_wizard", Object.assign(
            { additionalContext: context }, this.reloadAfterDialog()));
    }

    deleteAttendance(attendance) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete Attendance"),
            body: _t("Delete the attendance from %(start)s to %(end)s? This cannot be undone.")
                .replace("%(start)s", attendance.check_in || "").replace("%(end)s", attendance.check_out || "-"),
            confirm: async () => {
                await this.orm.call(MODEL, "delete_attendance", [attendance.id]);
                this.notification.add(_t("Attendance deleted."), { type: "success" });
                await this.loadTab();
            },
            cancel: () => {},
        });
    }

    async openAttendanceList(day) {
        const action = await this.orm.call(MODEL, "open_attendances", [this.state.calendar.employee.id, day ? day.date : false]);
        this.actionService.doAction(action);
    }

    // ------------------------------------------------------------------ overview charts

    get trendChart() {
        const trend = (this.state.overview && this.state.overview.trend) || [];
        const max = Math.max(1, ...trend.map((t) => Math.max(t.expected, t.present)));
        const step = trend.length > 1 ? TREND_W / (trend.length - 1) : TREND_W;
        const y = (v) => TREND_H - (v / max) * (TREND_H - 16) - 4;
        const points = (key) => trend.map((t, i) => `${(i * step).toFixed(1)},${y(t[key]).toFixed(1)}`).join(" ");
        return {
            width: TREND_W, height: TREND_H, max,
            present: points("present"), expected: points("expected"),
            area: trend.length ? `0,${TREND_H} ${points("present")} ${((trend.length - 1) * step).toFixed(1)},${TREND_H}` : "",
            dots: trend.map((t, i) => ({ x: i * step, y: y(t.present), t })),
            labels: trend.filter((t, i) => i % Math.ceil(trend.length / 8 || 1) === 0).map((t) => ({
                x: trend.indexOf(t) * step, text: t.day,
            })),
        };
    }

    barWidth(value, list, key) {
        const max = Math.max(1, ...list.map((i) => i[key] || 0));
        return `width: ${Math.max(2, (100 * (value || 0)) / max).toFixed(1)}%`;
    }

    barHeight(value, list, key) {
        const max = Math.max(1, ...list.map((i) => i[key] || 0));
        return `height: ${((100 * (value || 0)) / max).toFixed(1)}%`;
    }

    rateStyle(value) {
        return `width: ${Math.max(0, Math.min(100, value || 0)).toFixed(1)}%`;
    }

    get sortedEmployees() {
        const rows = ((this.state.overview && this.state.overview.rows) || []).slice();
        const key = this.state.employeeSort;
        if (key === "name") {
            return rows.sort((a, b) => a.name.localeCompare(b.name));
        }
        return rows.sort((a, b) => (b[key] || 0) - (a[key] || 0) || a.name.localeCompare(b.name));
    }

    sortEmployees(key) {
        this.state.employeeSort = key;
    }

    // ------------------------------------------------------------------ leaves

    get donut() {
        const types = (this.state.leaves && this.state.leaves.types) || [];
        const total = types.reduce((s, t) => s + t.days, 0);
        const radius = 60;
        const circumference = 2 * Math.PI * radius;
        let offset = 0;
        return {
            total, radius, circumference,
            segments: types.map((t, i) => {
                const length = total ? (t.days / total) * circumference : 0;
                const segment = {
                    name: t.name, days: t.days, color: DONUT_COLORS[i % DONUT_COLORS.length],
                    dash: `${length.toFixed(2)} ${(circumference - length).toFixed(2)}`, offset: (-offset).toFixed(2),
                    share: total ? Math.round((100 * t.days) / total) : 0,
                };
                offset += length;
                return segment;
            }),
        };
    }

    async decideLeave(leave, approve) {
        try {
            await this.orm.call(MODEL, approve ? "approve_leave" : "refuse_leave", [leave.id]);
            this.notification.add(approve ? _t("Time off approved.") : _t("Time off refused."), { type: "success" });
        } finally {
            await this.loadTab();
        }
    }

    openLeave(leave) {
        this.actionService.doAction({
            type: "ir.actions.act_window", res_model: "hr.leave", res_id: leave.id, views: [[false, "form"]],
            target: "new", name: _t("Time Off"),
        }, this.reloadAfterDialog());
    }

    // ------------------------------------------------------------------ reports

    get periodBounds() {
        const f = this.state.filters;
        const last = new Date(f.year, f.month, 0).getDate();
        const pad = (n) => String(n).padStart(2, "0");
        return [`${f.year}-${pad(f.month)}-01`, `${f.year}-${pad(f.month)}-${pad(last)}`];
    }

    openReport() {
        const [start, end] = this.periodBounds;
        const f = this.state.filters;
        this.actionService.doAction("axs_attendance_dashboard.action_axa_report_wizard", {
            additionalContext: {
                default_date_from: start, default_date_to: end, default_company_id: f.company_id || false,
                default_department_id: f.department_id || false,
                default_employee_ids: f.employee_id ? [f.employee_id] : [],
            },
        });
    }

    openMail() {
        const f = this.state.filters;
        const ids = this.employeeOptions.filter((e) => !f.employee_id || e.id === f.employee_id).map((e) => e.id);
        this.actionService.doAction("axs_attendance_dashboard.action_axa_mail_wizard", {
            additionalContext: {
                default_month: String(f.month), default_year: String(f.year), default_employee_ids: ids,
            },
        });
    }
}

registry.category("actions").add("axs_attendance_dashboard.dashboard", AxaAttendanceDashboard);
