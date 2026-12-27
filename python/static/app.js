/* =============================================================================
   VARIO Web App — Frontend Logic
   Handles: CSV drag-and-drop upload, API calls, Chart.js rendering, tab switching
   ============================================================================= */

'use strict';

// ─────────────────────────────────────────────────────────────────────────────
//  Globals
// ─────────────────────────────────────────────────────────────────────────────
let sessionId     = null;
let chartInstances = {};   // { id: Chart }

const STATUS_MSGS = [
  '⏳ Memuat dan memvalidasi CSV...',
  '🔢 Menormalkan koordinat GPS...',
  '🌿 Menghitung skor VCS dan kelas kerapatan...',
  '🗺️  Membangun peta satelit interaktif...',
  '📊 Menyiapkan grid zona preskripsi...',
  '🖼️  Merender heatmap profil timeline...',
  '✅ Hampir selesai...',
];
let statusIdx = 0, statusTimer = null;

// ─────────────────────────────────────────────────────────────────────────────
//  DOM refs
// ─────────────────────────────────────────────────────────────────────────────
const uploadSection    = document.getElementById('upload-section');
const resultSection    = document.getElementById('result-section');
const processingOverlay = document.getElementById('processing-overlay');
const statusMsg        = document.getElementById('status-msg');
const dropZone         = document.getElementById('drop-zone');
const fileInput        = document.getElementById('file-input');

// ─────────────────────────────────────────────────────────────────────────────
//  Upload Zone: drag & drop + click
// ─────────────────────────────────────────────────────────────────────────────
dropZone.addEventListener('dragover', e => {
  e.preventDefault();
  dropZone.classList.add('drag-over');
});

dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));

dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) handleFile(file);
});

dropZone.addEventListener('click', () => fileInput.click());

fileInput.addEventListener('change', () => {
  if (fileInput.files[0]) handleFile(fileInput.files[0]);
});

document.getElementById('btn-upload-new')?.addEventListener('click', resetToUpload);

// ─────────────────────────────────────────────────────────────────────────────
//  File Handling
// ─────────────────────────────────────────────────────────────────────────────
function handleFile(file) {
  if (!file.name.toLowerCase().endsWith('.csv')) {
    showError('File harus berformat .csv');
    return;
  }
  uploadFile(file);
}

async function uploadFile(file) {
  showProcessing(true);

  const formData = new FormData();
  formData.append('file', file);

  try {
    const resp = await fetch('/api/upload', { method: 'POST', body: formData });
    const json = await resp.json();

    if (!resp.ok) {
      throw new Error(json.error || 'Upload gagal');
    }

    sessionId = json.session_id;
    showProcessing(false);
    renderResults(json, file.name);

  } catch (err) {
    showProcessing(false);
    showError('❌ ' + err.message);
  }
}

// ─────────────────────────────────────────────────────────────────────────────
//  Processing overlay
// ─────────────────────────────────────────────────────────────────────────────
function showProcessing(on) {
  if (on) {
    processingOverlay.classList.add('active');
    statusIdx = 0;
    statusMsg.textContent = STATUS_MSGS[0];
    statusTimer = setInterval(() => {
      statusIdx = (statusIdx + 1) % STATUS_MSGS.length;
      statusMsg.textContent = STATUS_MSGS[statusIdx];
    }, 1200);
  } else {
    processingOverlay.classList.remove('active');
    clearInterval(statusTimer);
  }
}

// ─────────────────────────────────────────────────────────────────────────────
//  Render All Results
// ─────────────────────────────────────────────────────────────────────────────
function renderResults(data, filename) {
  uploadSection.style.display = 'none';
  resultSection.classList.add('active');

  // Filename badge
  document.getElementById('result-filename').textContent = filename;

  // GPS / simulated notice
  const simNotice = document.getElementById('sim-notice');
  if (simNotice) {
    simNotice.style.display = data.map_meta.is_simulated ? 'flex' : 'none';
  }

  // Flight Takeoff & Dropout notice
  const flightNotice = document.getElementById('flight-notice');
  const flightNoticeText = document.getElementById('flight-notice-text');
  if (flightNotice && flightNoticeText) {
    const tMeta = data.takeoff_meta || {};
    const dMeta = data.dropout_meta || {};
    let msgParts = [];

    if (tMeta.takeoff_detected) {
      msgParts.push(`🛫 <strong>Takeoff Terverifikasi:</strong> Detik ke-<strong>${tMeta.takeoff_time_s}s</strong> • <strong>${tMeta.excluded_points} titik</strong> diam di darat diabaikan.`);
    } else {
      msgParts.push(`ℹ️ <strong>Status Log:</strong> ${tMeta.message || 'Semua titik dianalisis'}.`);
    }

    if (dMeta.has_dropouts) {
      msgParts.push(`🔮 <strong>Sensor Dropout:</strong> <strong>${dMeta.dropout_count} titik (${dMeta.dropout_pct}%)</strong> hilang pantulan (0 cm) saat terbang — diimputasi dengan prediksi kontinuitas & ditandai titik <strong>ungu</strong> pada peta.`);
    }

    flightNoticeText.innerHTML = msgParts.join(' &nbsp;|&nbsp; ');
    flightNotice.style.display = 'flex';
  }

  // Stats cards
  const s = data.summary;
  const excText = s.excluded_pts ? ` (${s.excluded_pts} darat diabaikan)` : '';
  const dropText = s.dropout_pts ? ` • ${s.dropout_pts} prediksi` : '';
  setStatCard('stat-total',     formatNum(s.total_pts),     `${(s.duration_s / 60).toFixed(1)} menit terbang${excText}`);
  setStatCard('stat-canopy',    formatNum(s.canopy_pts),    `${s.canopy_pct}% dari area terbang${dropText}`, '--green');
  setStatCard('stat-vcs',       s.max_vcs.toFixed(3),       `Rata-rata: ${s.avg_vcs.toFixed(3)}`, '--red');
  setStatCard('stat-chemical',  s.chemical_saved + '%',     'hemat vs semprot seragam penuh', '--cyan');

  // Charts
  renderCharts(data);

  // Map iframe
  const mapIframe = document.getElementById('map-iframe');
  mapIframe.src = `/api/map/${sessionId}?t=${Date.now()}`;

  // Profile image
  const profileImg = document.getElementById('profile-img');
  profileImg.src = `/api/profile/${sessionId}?t=${Date.now()}`;
  profileImg.onload = () => profileImg.style.opacity = 1;

  // Prescription download link
  document.getElementById('btn-download-csv').href = `/api/prescription/${sessionId}`;

  // Hotspots table
  renderHotspotTable(data.hotspots);

  // Switch to first tab (map)
  switchTab('map');
}

function setStatCard(id, value, sub, accentVar) {
  const el = document.getElementById(id);
  if (!el) return;
  el.querySelector('.stat-value').innerHTML = value;
  el.querySelector('.stat-sub').textContent = sub;
  if (accentVar) el.style.setProperty('--accent-color', `var(${accentVar})`);
}

function formatNum(n) {
  return n.toLocaleString('id-ID');
}

// ─────────────────────────────────────────────────────────────────────────────
//  Tab Switching
// ─────────────────────────────────────────────────────────────────────────────
function switchTab(tabId) {
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === tabId);
  });
  document.querySelectorAll('.tab-panel').forEach(panel => {
    panel.classList.toggle('active', panel.id === 'tab-' + tabId);
  });
}

document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});

// ─────────────────────────────────────────────────────────────────────────────
//  Chart.js Rendering
// ─────────────────────────────────────────────────────────────────────────────
const CHART_DEFAULTS = {
  color: '#94a3b8',
  plugins: {
    legend: {
      labels: { color: '#94a3b8', font: { size: 11 }, boxWidth: 14 }
    },
    tooltip: {
      backgroundColor: 'rgba(13,27,46,0.9)',
      borderColor: 'rgba(56,189,248,0.3)',
      borderWidth: 1,
      titleColor: '#f1f5f9',
      bodyColor: '#94a3b8',
    }
  }
};

function destroyChart(id) {
  if (chartInstances[id]) {
    chartInstances[id].destroy();
    delete chartInstances[id];
  }
}

function renderCharts(data) {
  const ts = data.timeseries;

  // ── 1. VCS Timeline + Canopy Height ──
  destroyChart('chart-timeline');
  chartInstances['chart-timeline'] = new Chart(document.getElementById('chart-timeline'), {
    type: 'line',
    data: {
      labels: ts.timestamps,
      datasets: [
        {
          label: 'Skor VCS (0–1)',
          data: ts.vcs,
          borderColor: '#ef4444',
          backgroundColor: 'rgba(239,68,68,0.08)',
          fill: true,
          tension: 0.2,
          borderWidth: 2,
          pointRadius: 0,
          yAxisID: 'yVCS',
        },
        {
          label: 'Tinggi Kanopi (cm)',
          data: ts.canopy_h,
          borderColor: '#22c55e',
          backgroundColor: 'rgba(34,197,94,0.06)',
          fill: true,
          tension: 0.2,
          borderWidth: 1.5,
          pointRadius: 0,
          yAxisID: 'yH',
        }
      ]
    },
    options: {
      responsive: true,
      interaction: { mode: 'index', intersect: false },
      scales: {
        x: {
          title: { display: true, text: 'Waktu Terbang (detik)', color: '#64748b', font: { size: 11 } },
          grid: { color: 'rgba(51,65,85,0.4)' },
          ticks: { color: '#64748b', maxTicksLimit: 10 }
        },
        yVCS: {
          type: 'linear', position: 'left',
          min: 0, max: 1,
          title: { display: true, text: 'VCS Score', color: '#ef4444', font: { size: 11 } },
          grid: { color: 'rgba(51,65,85,0.4)' },
          ticks: { color: '#64748b' }
        },
        yH: {
          type: 'linear', position: 'right',
          title: { display: true, text: 'Tinggi Kanopi (cm)', color: '#22c55e', font: { size: 11 } },
          grid: { drawOnChartArea: false },
          ticks: { color: '#64748b' }
        }
      },
      plugins: CHART_DEFAULTS.plugins,
    }
  });

  // ── 2. Density Donut ──
  destroyChart('chart-density');
  const dc = data.density_counts;
  chartInstances['chart-density'] = new Chart(document.getElementById('chart-density'), {
    type: 'doughnut',
    data: {
      labels: ['NONE (0 PWM)', 'SPARSE (90 PWM)', 'MEDIUM (170 PWM)', 'DENSE (255 PWM)'],
      datasets: [{
        data: [dc.NONE, dc.SPARSE, dc.MEDIUM, dc.DENSE],
        backgroundColor: ['rgba(56,189,248,0.75)', 'rgba(34,197,94,0.75)',
                          'rgba(245,158,11,0.75)', 'rgba(239,68,68,0.75)'],
        borderColor: '#0d1b2e',
        borderWidth: 3,
        hoverOffset: 8,
      }]
    },
    options: {
      responsive: true,
      cutout: '68%',
      plugins: {
        ...CHART_DEFAULTS.plugins,
        legend: { position: 'bottom', labels: { color: '#94a3b8', font: { size: 11 }, boxWidth: 12, padding: 12 } }
      }
    }
  });

  // ── 3. PWM Profile ──
  destroyChart('chart-pwm');
  chartInstances['chart-pwm'] = new Chart(document.getElementById('chart-pwm'), {
    type: 'line',
    data: {
      labels: ts.timestamps,
      datasets: [{
        label: 'Nozzle PWM Output (0–255)',
        data: ts.pwm,
        borderColor: '#38bdf8',
        backgroundColor: 'rgba(56,189,248,0.12)',
        fill: true,
        stepped: true,
        borderWidth: 1.5,
        pointRadius: 0,
      }]
    },
    options: {
      responsive: true,
      scales: {
        x: {
          title: { display: true, text: 'Waktu (detik)', color: '#64748b' },
          grid: { color: 'rgba(51,65,85,0.4)' },
          ticks: { color: '#64748b', maxTicksLimit: 8 }
        },
        y: {
          min: 0, max: 270,
          title: { display: true, text: 'Duty Cycle PWM', color: '#38bdf8' },
          grid: { color: 'rgba(51,65,85,0.4)' },
          ticks: { color: '#64748b' }
        }
      },
      plugins: CHART_DEFAULTS.plugins,
    }
  });

  // ── 4. Sensor Data ──
  destroyChart('chart-sensor');
  chartInstances['chart-sensor'] = new Chart(document.getElementById('chart-sensor'), {
    type: 'line',
    data: {
      labels: ts.timestamps,
      datasets: [
        {
          label: 'LiDAR Dist (cm)',
          data: ts.dist,
          borderColor: '#06b6d4',
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.1,
        },
        {
          label: 'Drone Alt (cm)',
          data: ts.alt,
          borderColor: '#a855f7',
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.1,
        },
        {
          label: 'Texture Sigma',
          data: ts.sigma,
          borderColor: '#f59e0b',
          borderWidth: 1.2,
          borderDash: [4, 4],
          pointRadius: 0,
          tension: 0.1,
        }
      ]
    },
    options: {
      responsive: true,
      scales: {
        x: {
          title: { display: true, text: 'Waktu (s)', color: '#64748b' },
          grid: { color: 'rgba(51,65,85,0.4)' },
          ticks: { color: '#64748b', maxTicksLimit: 8 }
        },
        y: {
          grid: { color: 'rgba(51,65,85,0.4)' },
          ticks: { color: '#64748b' },
          title: { display: true, text: 'Nilai Sensor', color: '#94a3b8' }
        }
      },
      plugins: CHART_DEFAULTS.plugins,
    }
  });
}

// ─────────────────────────────────────────────────────────────────────────────
//  Hotspot Table
// ─────────────────────────────────────────────────────────────────────────────
function renderHotspotTable(hotspots) {
  const tbody = document.getElementById('hotspot-tbody');
  if (!hotspots || hotspots.length === 0) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:24px;color:var(--text-muted);">
      Tidak ada kanopi signifikan terdeteksi (semua kelas NONE)
    </td></tr>`;
    return;
  }

  tbody.innerHTML = hotspots.map(r => `
    <tr>
      <td>${r.time_sec.toFixed(1)}s</td>
      <td><span class="badge-density badge-${r.density_name}">${r.density_name}</span></td>
      <td>${r.vcs.toFixed(3)}</td>
      <td>${r.canopy_h_cm.toFixed(1)} cm</td>
      <td>${r.dist_cm} cm</td>
      <td>${r.alt_cm} cm</td>
      <td>${r.sigma.toFixed(2)}</td>
      <td>PWM ${r.pwm_duty}</td>
      <td>${r.lat_deg.toFixed(6)}, ${r.lon_deg.toFixed(6)}</td>
    </tr>
  `).join('');
}

// ─────────────────────────────────────────────────────────────────────────────
//  Error display
// ─────────────────────────────────────────────────────────────────────────────
function showError(msg) {
  const existing = document.getElementById('error-toast');
  if (existing) existing.remove();

  const toast = document.createElement('div');
  toast.id = 'error-toast';
  toast.style.cssText = `
    position: fixed; bottom: 32px; right: 32px; z-index: 9999;
    background: rgba(239,68,68,0.12); border: 1px solid rgba(239,68,68,0.4);
    backdrop-filter: blur(12px); color: #ef4444;
    padding: 14px 20px; border-radius: 10px;
    font-size: 14px; font-weight: 500; max-width: 360px;
    box-shadow: 0 8px 32px rgba(0,0,0,0.4);
    animation: slideUp 0.3s ease;
  `;
  toast.textContent = msg;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 5000);
}

// ─────────────────────────────────────────────────────────────────────────────
//  Reset to upload screen
// ─────────────────────────────────────────────────────────────────────────────
function resetToUpload() {
  resultSection.classList.remove('active');
  uploadSection.style.display = 'flex';
  fileInput.value = '';
  sessionId = null;
  // Destroy all chart instances
  Object.values(chartInstances).forEach(c => c.destroy());
  chartInstances = {};
}
