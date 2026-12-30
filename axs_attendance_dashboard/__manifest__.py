{
    'name': 'AXSync Attendance Dashboard',
    'version': '17.0.1.0.0',
    'summary': 'Attendance and leave dashboard: today, monthly calendar, overview analytics, leave approvals, '
               'Excel and PDF reports, monthly emails',
    'description': """
Attendance dashboard for HR and team leads: who is present, late, absent or on leave today, a monthly attendance
calendar per employee with record editing, attendance rate, late check-ins, early departures and overtime, working
hours charts, top employees, leave approvals and leave type analytics, Excel and PDF reports and monthly summary
emails. Schedule aware, with grace periods and default working hours.
""",
    'category': 'Human Resources/Attendances',
    'author': 'AXSync',
    'website': 'https://axsync.com',
    'support': 'hunain@axsync.com',
    'license': 'OPL-1',
    'price': 15.0,
    'currency': 'USD',
    'depends': ['hr_attendance', 'hr_holidays'],
    'data': [
        'security/ir.model.access.csv',
        'data/data.xml',
        'report/report.xml',
        'report/report_templates.xml',
        'views/res_config_settings_views.xml',
        'wizard/report_wizard_views.xml',
        'wizard/mail_wizard_views.xml',
        'wizard/attendance_wizard_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'axs_attendance_dashboard/static/src/scss/dashboard.scss',
            'axs_attendance_dashboard/static/src/js/dashboard.js',
            'axs_attendance_dashboard/static/src/xml/dashboard.xml',
        ],
    },
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
}
