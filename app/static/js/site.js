'use strict';

function applyIcons() {
    window.lucide?.createIcons();
}

const theme = document.documentElement;
try {
    const preferred = localStorage.getItem('nexora-theme');
    if (preferred === 'dark' || preferred === 'light') theme.dataset.theme = preferred;
} catch { /* Keep the workspace preference when storage is inaccessible. */ }

function chartColors() {
    const styles = getComputedStyle(theme);
    return Object.fromEntries(['accent', 'muted', 'line', 'violet', 'blue', 'surface'].map(
        name => [name, styles.getPropertyValue('--' + name).trim()]
    ));
}

const analytics = {
    participation: { caption: 'Ballots submitted', name: 'Ballots', type: 'bar' },
    registration: { caption: 'New registrations per day', name: 'Registrations', type: 'line' },
    verification: { caption: 'Successful verification checks', name: 'Checks', type: 'bar' },
    history: { caption: 'Turnout as a share of eligibility', name: 'Turnout', type: 'bar', percent: true }
};

function drawCharts() {
    if (!window.Chart) return;
    const colors = chartColors();
    const dashboard = document.querySelector('[data-dashboard-chart]');
    if (dashboard) {
        const value = document.querySelector('[data-chart-select]').value;
        const series = JSON.parse(dashboard.dataset.values)[value];
        const display = analytics[value];
        document.querySelector('[data-chart-caption]').textContent = display.caption;
        Chart.getChart(dashboard)?.destroy();
        new Chart(dashboard, {
            type: display.type,
            data: {
                labels: series.labels,
                datasets: [{
                    label: display.name, data: series.values,
                    backgroundColor: display.type === 'line' ? colors.accent :
                        series.labels.map((_, index) => [colors.accent, colors.blue, colors.violet][index % 3]),
                    borderColor: colors.accent, borderWidth: display.type === 'line' ? 2 : 0,
                    pointRadius: 3, tension: .3, borderRadius: 6, maxBarThickness: 55
                }]
            },
            options: {
                responsive: true, maintainAspectRatio: false, animation: false,
                scales: {
                    x: { grid: { display: false }, ticks: { color: colors.muted, font: { size: 10 }, maxRotation: 0,
                        callback(index) { const label = this.getLabelForValue(index); return label.length > 24 ? label.slice(0, 22) + '…' : label; } } },
                    y: { beginAtZero: true, suggestedMax: display.percent ? 100 : 4, border: { display: false },
                        grid: { color: colors.line }, ticks: { color: colors.muted, precision: 0,
                            callback: value => display.percent ? value + '%' : value } }
                },
                plugins: { legend: { display: false } }
            }
        });
    }
    document.querySelectorAll('[data-results-chart]').forEach(canvas => {
        const rows = JSON.parse(canvas.dataset.rows);
        Chart.getChart(canvas)?.destroy();
        new Chart(canvas, {
            type: 'bar',
            data: { labels: rows.map(row => row[0]),
                datasets: [{ label: 'Votes', data: rows.map(row => row[1]), backgroundColor: colors.accent,
                    borderRadius: 5, maxBarThickness: 28 }] },
            options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
                scales: { x: { beginAtZero: true, grid: { color: colors.line }, ticks: { color: colors.muted, precision: 0 } },
                    y: { grid: { display: false }, ticks: { color: colors.muted } } },
                plugins: { legend: { display: false } } }
        });
    });
}

applyIcons();
drawCharts();
document.querySelector('[data-chart-select]')?.addEventListener('change', drawCharts);
document.querySelectorAll('[data-theme-toggle]').forEach(button => {
    button.addEventListener('click', () => {
        theme.dataset.theme = theme.dataset.theme === 'dark' ? 'light' : 'dark';
        try { localStorage.setItem('nexora-theme', theme.dataset.theme); } catch { /* Session-only change. */ }
        drawCharts();
    });
});
const menu = document.querySelector('[data-menu]');
const sidebar = document.querySelector('#sidebar');
menu?.addEventListener('click', () => {
    const open = sidebar.classList.toggle('visible');
    menu.setAttribute('aria-expanded', String(open));
    if (open) sidebar.querySelector('a')?.focus();
});
document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && sidebar?.classList.contains('visible')) {
        sidebar.classList.remove('visible');
        menu.setAttribute('aria-expanded', 'false');
        menu.focus();
    }
});
document.addEventListener('click', event => {
    if (sidebar?.classList.contains('visible') && !sidebar.contains(event.target) && !menu.contains(event.target)) {
        sidebar.classList.remove('visible');
        menu.setAttribute('aria-expanded', 'false');
    }
});
document.querySelectorAll('[data-dismiss]').forEach(button => {
    button.addEventListener('click', () => button.closest('.toast')?.remove());
});
document.querySelectorAll('[data-back]').forEach(button => {
    button.addEventListener('click', () => history.back());
});
document.querySelectorAll('[data-print]').forEach(button => {
    button.addEventListener('click', () => window.print());
});

const dialog = document.querySelector('#confirm-dialog');
let pendingForm;
document.querySelectorAll('form[data-confirm]').forEach(form => {
    form.addEventListener('submit', event => {
        if (form.dataset.confirmed === 'yes') return;
        event.preventDefault();
        pendingForm = form;
        dialog.returnValue = '';
        dialog.querySelector('#confirm-title').textContent = form.dataset.confirmTitle || 'Confirm change';
        dialog.querySelector('[data-dialog-message]').textContent = form.dataset.confirm;
        dialog.showModal();
    });
    form.querySelector('[data-confirm-button]').disabled = false;
});
dialog?.addEventListener('close', () => {
    if (dialog.returnValue === 'confirm' && pendingForm) {
        pendingForm.dataset.confirmed = 'yes';
        pendingForm.requestSubmit();
    }
    pendingForm = null;
});

const deviceStatus = document.querySelector('[data-device-status]');
if (deviceStatus) {
    if (!navigator.mediaDevices?.getUserMedia) {
        deviceStatus.textContent = 'Unavailable';
    } else {
        navigator.mediaDevices.enumerateDevices().then(devices => {
            deviceStatus.textContent = devices.some(device => device.kind === 'videoinput') ? 'Detected' : 'Not detected';
        }).catch(() => { deviceStatus.textContent = 'Check in terminal'; });
    }
}
