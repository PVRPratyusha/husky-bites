// Husky Bites - vendor dashboard: calls sp_vendor_report via the Flask API.
// Every number on this page comes straight from that procedure's three
// result sets (summary, per-outlet revenue, top 5 items).

let chart, cuisineChart, paymentChart;

// Same tested palette as the map: blue, orange, aqua. Each slice also has
// a text label (legend and table), so color is never the only cue.
const PAYMENT_COLORS = { card: '#257de0', mobile: '#f47230', cash: '#00b894' };

// Review comments are free text: escape them before inserting as HTML.
function esc(text) {
  return String(text).replace(/[&<>"']/g, ch => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}

function pct(n) {
  return (n > 0 ? '+' : '') + n + '%';
}

// Sales alerts (Q26): outlets whose last 28 days fell at least 15 points
// more than the campus, with their least-sold dishes and 1-2 star reviews.
function renderAlerts(a) {
  const campus = a.campus_change_pct;
  document.getElementById('alertsHint').textContent =
    `Completed orders in the 28 days up to ${a.as_of} compared with the 28 days before` +
    (campus != null ? `. Campus-wide change: ${pct(campus)}.` : '.') +
    ' An outlet is flagged when it falls at least 15 points more than the campus.';

  const list = document.getElementById('alertsList');
  if (a.not_enough_history) {
    list.innerHTML = `<p class="muted">Alerts need 56 days of data before the "To" date; choose ${a.earliest_as_of} or later.</p>`;
    return;
  }
  if (!a.outlets.length) {
    list.innerHTML = '<p class="ok">No outlet of this vendor is falling behind the campus trend.</p>';
    return;
  }
  list.innerHTML = a.outlets.map(o => {
    const items = o.least_sold.map(i => `
      <tr><td>${esc(i.item_name)}</td><td>$${money(i.price)}</td>
          <td>${i.recent_units}</td><td>${i.prior_units}</td></tr>`).join('');
    const reviews = o.negative_reviews.length
      ? o.negative_reviews.map(rv => `
          <div class="meta">${'★'.repeat(rv.rating)}${'☆'.repeat(5 - rv.rating)}
            ${rv.review_date}: ${rv.comment ? esc(rv.comment) : '(no comment)'}</div>`).join('')
      : '<p class="muted">No 1&ndash;2 star reviews in the last 28 days.</p>';
    return `
      <div class="alert-item">
        <strong>${esc(o.outlet)}</strong>
        <span class="alert-drop">orders ${o.prior_orders} &rarr; ${o.recent_orders} (${pct(o.outlet_change_pct)})</span>
        <div class="layout alert-detail">
          <div>
            <h3>Least-sold items</h3>
            <table class="data-table">
              <thead><tr><th>Item</th><th>Price</th><th>Last 28 days</th><th>28 days before</th></tr></thead>
              <tbody>${items}</tbody>
            </table>
          </div>
          <div>
            <h3>Negative feedback</h3>
            ${reviews}
          </div>
        </div>
      </div>`;
  }).join('');
}

function money(n) {
  return Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

async function loadVendors() {
  const res = await fetch('/api/vendors');
  const vendors = await res.json();
  const select = document.getElementById('vendorSelect');
  select.innerHTML = vendors
    .map(v => `<option value="${v.vendor_id}">${v.business_name}</option>`)
    .join('');
}

async function runReport() {
  const vendor_id = document.getElementById('vendorSelect').value;
  const from = document.getElementById('fromInput').value;
  const to = document.getElementById('toInput').value;
  if (!vendor_id) return;

  const params = new URLSearchParams({ vendor_id, from, to });
  const res = await fetch('/api/vendor-report?' + params.toString());
  const data = await res.json();
  if (!res.ok) { alert(data.error); return; }

  document.getElementById('summaryPanel').classList.remove('hidden');
  document.getElementById('detailPanel').classList.remove('hidden');
  document.getElementById('demandPanel').classList.remove('hidden');
  document.getElementById('marginPanel').classList.remove('hidden');
  document.getElementById('alertsPanel').classList.remove('hidden');
  renderAlerts(data.alerts);

  const s = data.summary;
  document.getElementById('summaryTitle').textContent =
    `${s.business_name} - ${s.period_from} to ${s.period_to}`;
  document.getElementById('statOrders').textContent = s.completed_orders;
  document.getElementById('statRevenue').textContent = '$' + money(s.revenue);
  document.getElementById('statCost').textContent = '$' + money(s.supply_cost);
  document.getElementById('statProfit').textContent = '$' + money(s.profit);
  document.getElementById('statMargin').textContent = (s.margin_pct ?? 'n/a') + (s.margin_pct != null ? '%' : '');

  const outletBody = document.querySelector('#outletTable tbody');
  outletBody.innerHTML = data.outlets.map(o => `
    <tr><td>${o.outlet}</td><td>${o.outlet_type}</td><td>${o.cuisine}</td><td>${o.completed_orders}</td><td>$${money(o.revenue)}</td></tr>
  `).join('');

  const itemsBody = document.querySelector('#itemsTable tbody');
  itemsBody.innerHTML = data.top_items.map(i => `
    <tr><td>${i.item_name}</td><td>${i.outlet}</td><td>${i.units_sold}</td><td>$${money(i.revenue)}</td></tr>
  `).join('');

  const profitBody = document.querySelector('#itemProfitTable tbody');
  profitBody.innerHTML = data.item_profitability.map(i => {
    const losing = i.gross_margin < 0;
    const marginCell = losing
      ? `<span class="err">$${money(i.gross_margin)}</span>`
      : `$${money(i.gross_margin)}`;
    return `<tr><td>${i.item_name}</td><td>${i.outlet}</td><td>$${money(i.price)}</td>
             <td>$${money(i.food_cost)}</td><td>${marginCell}</td><td>${i.food_cost_pct}%</td></tr>`;
  }).join('');

  const ctx = document.getElementById('outletChart');
  const labels = data.outlets.map(o => o.outlet);
  const values = data.outlets.map(o => o.revenue);
  if (chart) chart.destroy();
  chart = new Chart(ctx, {
    type: 'bar',
    data: { labels, datasets: [{ label: 'Revenue ($)', data: values, backgroundColor: '#257de0' }] },
    options: { responsive: true, plugins: { legend: { display: false } } }
  });

  const cuisineBody = document.querySelector('#cuisineTable tbody');
  cuisineBody.innerHTML = data.cuisines.map(c => `
    <tr><td>${c.cuisine}</td><td>${c.completed_orders}</td><td>$${money(c.revenue)}</td></tr>
  `).join('');

  const cuisineCtx = document.getElementById('cuisineChart');
  if (cuisineChart) cuisineChart.destroy();
  cuisineChart = new Chart(cuisineCtx, {
    type: 'bar',
    data: {
      labels: data.cuisines.map(c => c.cuisine),
      datasets: [{ label: 'Completed orders', data: data.cuisines.map(c => c.completed_orders), backgroundColor: '#00b894' }]
    },
    options: { responsive: true, plugins: { legend: { display: false } } }
  });

  const totalOrders = data.payments.reduce((sum, p) => sum + p.completed_orders, 0);
  const paymentBody = document.querySelector('#paymentTable tbody');
  paymentBody.innerHTML = data.payments.map(p => `
    <tr><td>${p.payment_method}</td><td>${p.completed_orders}</td>
        <td>${totalOrders ? (100 * p.completed_orders / totalOrders).toFixed(1) : 0}%</td>
        <td>$${money(p.revenue)}</td></tr>
  `).join('');

  const paymentCtx = document.getElementById('paymentChart');
  if (paymentChart) paymentChart.destroy();
  paymentChart = new Chart(paymentCtx, {
    type: 'pie',
    data: {
      labels: data.payments.map(p => p.payment_method),
      datasets: [{
        data: data.payments.map(p => p.completed_orders),
        backgroundColor: data.payments.map(p => PAYMENT_COLORS[p.payment_method] || '#888888')
      }]
    },
    options: { responsive: true, plugins: { legend: { position: 'right' } } }
  });

  const ratingsBody = document.querySelector('#ratingsTable tbody');
  ratingsBody.innerHTML = data.ratings.map(r => `
    <tr><td>${r.outlet}</td><td>${r.avg_rating ?? 'no rating yet'}</td><td>${r.review_count}</td></tr>
  `).join('');

  const reviews = document.getElementById('recentReviews');
  reviews.innerHTML = data.recent_reviews.length
    ? data.recent_reviews.map(rv => `
        <div class="result-item">
          <div>
            <strong>${rv.outlet}</strong> &mdash; ${'★'.repeat(rv.rating)}${'☆'.repeat(5 - rv.rating)}
            <div class="meta">${rv.review_date}: ${rv.comment ?? '(no comment)'}</div>
          </div>
        </div>
      `).join('')
    : '<p class="muted">No reviews yet for this vendor\'s outlets.</p>';
}

document.addEventListener('DOMContentLoaded', () => {
  loadVendors();
  document.getElementById('runReportBtn').addEventListener('click', runReport);
});
