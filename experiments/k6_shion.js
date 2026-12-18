import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend, Rate } from 'k6/metrics';

const SHION_API_URL = (__ENV.SHION_API_URL || 'http://localhost:8000').replace(/\/+$/, '');
const IS_SMOKE = (__ENV.SMOKE || 'false').toLowerCase() === 'true';
const VUS = IS_SMOKE ? 1 : parseInt(__ENV.VUS || '1', 10);
const DURATION = IS_SMOKE ? '30s' : (__ENV.DURATION || '5m');
const SUMMARY_OUT = __ENV.SUMMARY_OUT || 'experiments/results/summary.json';

const reqDuration = new Trend('shion_http_duration_ms', true);
const errorRate = new Rate('shion_http_error_rate');

export const options = {
  vus: VUS,
  duration: DURATION,
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)'],
  thresholds: {
    http_req_failed: ['rate<0.05'],
    shion_http_error_rate: ['rate<0.05'],
  },
};

const WORKLOAD_MESSAGES = [
  // tambah_tugas
  'min tambah tugas sistem operasi laporan modul 3 deadline besok jam 23.59',
  'catet tugas kecerdasan buatan makalah ckai dikumpulkan jumat jam 5 sore',
  'tambahin pr basis data normalisasi erd deadline 20 desember',
  // tanya_jadwal
  'besok ada jadwal kuliah apa aja min?',
  'jadwal hari senin jam berapa dan ruang mana?',
  'cek jadwal matkul sistem operasi kelas 2025A',
  // minta_bantuan_belajar (scaffolding + CKAI)
  'shion jelasin cara kerja deadlock di sistem operasi dong',
  'bantu evaluasi pemakaian AI buat tugas makalah gw (ckai)',
  'ajarin cara memahami konsep paging tanpa langsung kasih jawaban',
  // obrolan_lain
  'halo shion lagi ngapain nih',
];

export default function () {
  const idx = (__VU - 1 + __ITER * 7) % WORKLOAD_MESSAGES.length;
  const text = WORKLOAD_MESSAGES[idx];

  const payload = JSON.stringify({
    chat_id: `k6-vu-${__VU}`,
    is_group: false,
    sender_number: `6281200000${__VU}`,
    text,
    source: 'loadtest',
  });

  const params = {
    headers: { 'Content-Type': 'application/json' },
    timeout: '60s',
  };

  const res = http.post(`${SHION_API_URL}/webhook/message`, payload, params);
  reqDuration.add(res.timings.duration);

  const ok = check(res, {
    'status is 200': (r) => r.status === 200,
    'has ok=true': (r) => {
      try {
        return JSON.parse(r.body).ok === true;
      } catch (_e) {
        return false;
      }
    },
  });
  errorRate.add(!ok);

  sleep(1);
}

export function handleSummary(data) {
  const dur = data.metrics.http_req_duration ? data.metrics.http_req_duration.values : {};
  const reqs = data.metrics.http_reqs ? data.metrics.http_reqs.values : {};
  const failed = data.metrics.shion_http_error_rate ? data.metrics.shion_http_error_rate.values : {};

  const summary = {
    vus: VUS,
    duration: DURATION,
    smoke: IS_SMOKE,
    total_requests: reqs.count || 0,
    rps: Number((reqs.rate || 0).toFixed(4)),
    error_rate: Number((failed.rate || 0).toFixed(4)),
    p50_ms: Number((dur['p(50)'] || dur.med || 0).toFixed(2)),
    p95_ms: Number((dur['p(95)'] || 0).toFixed(2)),
    p99_ms: dur['p(99)'] === undefined ? null : Number(dur['p(99)'].toFixed(2)),
    avg_ms: Number((dur.avg || 0).toFixed(2)),
  };

  return {
    [SUMMARY_OUT]: JSON.stringify(summary, null, 2),
  };
}
