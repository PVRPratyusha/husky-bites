// Husky Bites - vendor dashboard: calls sp_vendor_report via the Flask API.
// Every number on this page comes straight from that procedure's three
// result sets (summary, per-outlet revenue, top 5 items).

let chart, cuisineChart;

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
