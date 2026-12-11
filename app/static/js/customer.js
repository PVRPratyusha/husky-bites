// Husky Bites - customer page: map search, menu, cart, checkout.
// All data in this file comes from fetch() calls to the Flask API, which
// reads the real husky_bites MySQL database. Nothing here is hard-coded
// sample data except the default map center (a reference point, same one
// used as the example in queries.sql Q1).

let map, searchMarker, resultMarkers = [];
let isNightMode = null;
let selectedOutlet = null;   // {outlet_id, schedule_id, outlet}
let cart = [];               // [{item_id, item_name, price, quantity}]
let myCustomer = null;       // {customer_id, name}, set once by resolveCustomer()

function money(n) { return Number(n).toFixed(2); }

// ---------------------------------------------------------------------
// Map
// ---------------------------------------------------------------------
// A day/night look with zero API keys: OpenStreetMap's standard tiles
// need no account, so instead of switching tile providers (CARTO/Stadia
// now require a free-tier key), a CSS color-invert filter is applied to
// just the tile layer's pane ("night mode"). Markers live in Leaflet's
// separate overlay/marker panes, which this filter does not touch, so
// they stay their normal bright colors against the inverted basemap.
function setNightMode(on) {
  if (on === isNightMode) return;
  isNightMode = on;
  document.getElementById('map').classList.toggle('night-mode', on);
}

// "Auto" follows the simulated order time already chosen on this page
// (not the real wall clock - this app's "now" is simulated, see the
// date/time field), so the map looks like night once you pick an
// evening/night slot, the same way the real campus would.
function nightForWhen(whenValue) {
  const hour = parseInt((whenValue || '').split('T')[1]?.split(':')[0] ?? '12', 10);
  return hour >= 19 || hour < 6;
}

function applyMapStyle() {
  const mode = document.getElementById('mapStyleInput').value;
  const on = mode === 'auto' ? nightForWhen(document.getElementById('whenInput').value) : mode === 'night';
  setNightMode(on);
}

function initMap() {
  map = L.map('map').setView([HB.defaultLat, HB.defaultLon], 15);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; OpenStreetMap contributors'
  }).addTo(map);
  applyMapStyle();

  searchMarker = L.marker([HB.defaultLat, HB.defaultLon], { draggable: true }).addTo(map);
  searchMarker.bindTooltip('Your search location (drag me)');
  searchMarker.on('dragend', updateLatLonLabel);
  map.on('click', (e) => {
    searchMarker.setLatLng(e.latlng);
    updateLatLonLabel();
  });
  updateLatLonLabel();
}

function updateLatLonLabel() {
  const ll = searchMarker.getLatLng();
  document.getElementById('latLonLabel').textContent =
    `${ll.lat.toFixed(4)}, ${ll.lng.toFixed(4)}`;
}

function clearResultMarkers() {
  resultMarkers.forEach(m => map.removeLayer(m));
  resultMarkers = [];
}

// Hand-built line-style SVG icons (not emoji, which renders inconsistently
// across OS/browser fonts). White stroke so they read clearly on both the
// blue and orange badge backgrounds.
const ICON_SVG = {
  truck: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="white"
            stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
            <path d="M2 16V7a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v9"/>
            <path d="M14 10h4.3a1 1 0 0 1 .8.4l2 2.6a1 1 0 0 1 .2.6V16a1 1 0 0 1-1 1h-1.2"/>
            <path d="M9 17h4"/>
            <circle cx="6" cy="17.3" r="1.6"/>
            <circle cx="17.3" cy="17.3" r="1.6"/>
          </svg>`,
  store: `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="white"
            stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 9.5 4.2 4h15.6l1.2 5.5"/>
            <path d="M3 9.5a2.3 2.3 0 0 0 4.5.6 2.3 2.3 0 0 0 4.5-.6 2.3 2.3 0 0 0 4.5-.6 2.3 2.3 0 0 0 4.5.6"/>
            <path d="M4.5 10v9.5h15V10"/>
            <path d="M9.5 19.5v-5.5h5v5.5"/>
          </svg>`,
};

// Truck/shop glyph on a colored badge - identity is carried by the
// symbol itself, not just the color, same blue/orange as the legend.
function outletIcon(outlet_type) {
  const isTruck = outlet_type === 'food truck';
  return L.divIcon({
    className: 'outlet-marker-icon',
    html: `<div class="outlet-pin" style="background:${isTruck ? '#257de0' : '#f47230'}">${ICON_SVG[isTruck ? 'truck' : 'store']}</div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

// Real-data-derived "how busy is it" line. Food trucks get a genuine
// Quiet/Moderate/Busy estimate (orders already placed this slot vs. the
// truck's own max_orders_per_hour capacity, scaled to the slot length).
// Fixed stores have no equivalent capacity column in the schema, so
// rather than invent one, they just show the real order count.
function demandClass(row) {
  if (!row.demand_level) return '';
  return 'demand-' + row.demand_level.toLowerCase();
}
function demandText(row) {
  if (row.demand_level) {
    return `<span class="${demandClass(row)}">${row.demand_level}</span> (${row.orders_in_slot} order(s) placed this slot)`;
  }
  return `${row.orders_in_slot} order(s) placed this slot so far`;
}

function plotResults(rows) {
  clearResultMarkers();
  rows.forEach(row => {
    const marker = L.marker([row.latitude, row.longitude], { icon: outletIcon(row.outlet_type) }).addTo(map);
    // Hover tooltip: name, cuisine, hours and a real-data demand estimate.
    const tooltipHtml = `
      <strong>${row.outlet}</strong> (${row.outlet_type})<br>
      ${row.cuisine} &middot; ${row.start_time}&ndash;${row.end_time}<br>
      ${row.avg_rating != null ? row.avg_rating + ' ★' : 'no rating yet'}<br>
      ${demandText(row)}
    `;
    marker.bindTooltip(tooltipHtml, { direction: 'top', offset: [0, -16] });
    marker.on('click', () => selectOutlet(row));
    resultMarkers.push(marker);
  });
  if (rows.length) {
    const group = L.featureGroup(resultMarkers);
    map.fitBounds(group.getBounds().pad(0.3));
  }
}

// ---------------------------------------------------------------------
// Customer identity: resolved once, by ID or exact full name, the first
// time the field is left (or when needed for checkout). The app never
// lists other customers - this looks up and confirms exactly one match,
// so no other student's name/department is ever shown. The result is
// cached in myCustomer and reused for both recommendations and checkout.
// ---------------------------------------------------------------------
async function resolveCustomer() {
  const status = document.getElementById('customerStatus');
  const q = document.getElementById('customerQuery').value.trim();
  if (!q) { return myCustomer ? myCustomer.customer_id : null; }

  const res = await fetch('/api/customers/lookup?q=' + encodeURIComponent(q));
  const data = await res.json();
  if (!res.ok) {
    myCustomer = null;
    status.textContent = data.error;
    status.className = 'hint err';
    document.getElementById('orderingAs').textContent = 'not identified yet - enter your ID/name at the top of the page';
    return null;
  }

  myCustomer = data;
  status.textContent = `Hi ${data.name} (id ${data.customer_id}) - here's what your friends recommend.`;
  status.className = 'hint ok';
  document.getElementById('orderingAs').textContent = `${data.name} (id ${data.customer_id})`;
  loadRecommendations(data.customer_id);
  return data.customer_id;
}

async function loadRecommendations(customer_id) {
  const panel = document.getElementById('recommendationsPanel');
  const list = document.getElementById('recommendationsList');
  const res = await fetch(`/api/customers/${customer_id}/recommendations`);
  const rows = await res.json();
  panel.classList.remove('hidden');
  if (!rows.length) {
    list.innerHTML = '<p class="muted">None of your friends have favorited an outlet you haven\'t already tried.</p>';
    return;
  }
  list.innerHTML = rows.map(row => `
    <div class="result-item">
      <div>
        <strong>${row.outlet}</strong>
        <div class="meta">${row.cuisine} &middot; rated ${row.avg_rating ?? 'n/a'} &middot;
          favorited by ${row.friends_who_favorite} friend(s): ${row.friends}</div>
      </div>
    </div>
  `).join('');
}

// ---------------------------------------------------------------------
// Search
// ---------------------------------------------------------------------
async function runSearch() {
  const ll = searchMarker.getLatLng();
  const when = document.getElementById('whenInput').value;
  const allergen = document.getElementById('allergenInput').value;

  const params = new URLSearchParams({ lat: ll.lat, lon: ll.lng, when });
  if (allergen) params.set('allergen', allergen);

  const res = await fetch('/api/search?' + params.toString());
  const list = document.getElementById('resultsList');
  if (!res.ok) {
    list.innerHTML = `<p class="err">${(await res.json()).error || 'Search failed'}</p>`;
    clearResultMarkers();
    return;
  }
  const rows = await res.json();
  plotResults(rows);

  if (!rows.length) {
    list.innerHTML = '<p class="muted">Nothing open at that place and time. Try a different time within the data period.</p>';
    return;
  }
  list.innerHTML = rows.map(row => `
    <div class="result-item" data-outlet="${row.outlet_id}">
      <div>
        <strong>${row.outlet}</strong>
        <span class="pill ${row.outlet_type === 'food truck' ? 'truck' : 'store'}">${row.outlet_type}</span>
        <div class="meta">${row.cuisine} &middot; ${row.location} &middot; ${row.distance_m} m &middot;
          ${row.start_time}&ndash;${row.end_time} &middot; ${row.avg_rating ?? 'no rating yet'}</div>
        <div class="meta">${demandText(row)}</div>
      </div>
    </div>
  `).join('');
  list.querySelectorAll('.result-item').forEach((el, i) => {
    el.addEventListener('click', () => selectOutlet(rows[i]));
  });
}

// ---------------------------------------------------------------------
// Menu + cart
// ---------------------------------------------------------------------
async function selectOutlet(row) {
  selectedOutlet = row;
  cart = [];
  renderCart();

  const res = await fetch(`/api/outlets/${row.outlet_id}/menu`);
  const items = await res.json();

  document.getElementById('menuPanel').classList.remove('hidden');
  document.getElementById('cartPanel').classList.remove('hidden');
  document.getElementById('menuOutletName').textContent = `${row.outlet} - menu`;

  const list = document.getElementById('menuList');
  if (!items.length) {
    list.innerHTML = '<p class="muted">No available items right now.</p>';
    return;
  }
  list.innerHTML = items.map(item => `
    <div class="menu-item">
      <div>
        <strong>${item.item_name}</strong> ${item.is_vegetarian ? '<span class="pill veg">veg</span>' : ''}
        <div class="meta">${item.category} &middot; $${money(item.price)} &middot; allergens: ${item.allergens}</div>
      </div>
      <button data-id="${item.item_id}" data-name="${item.item_name}" data-price="${item.price}">+ Add</button>
    </div>
  `).join('');
  list.querySelectorAll('button').forEach(btn => {
    btn.addEventListener('click', () => addToCart(
      parseInt(btn.dataset.id, 10), btn.dataset.name, parseFloat(btn.dataset.price)
    ));
  });
}

function addToCart(item_id, item_name, price) {
  const existing = cart.find(c => c.item_id === item_id);
  if (existing) existing.quantity += 1;
  else cart.push({ item_id, item_name, price, quantity: 1 });
  renderCart();
}

function changeQty(item_id, delta) {
  const line = cart.find(c => c.item_id === item_id);
  if (!line) return;
  line.quantity += delta;
  if (line.quantity <= 0) cart = cart.filter(c => c.item_id !== item_id);
  renderCart();
}

function renderCart() {
  const list = document.getElementById('cartList');
  if (!cart.length) {
    list.innerHTML = '<p class="muted">No items yet.</p>';
  } else {
    list.innerHTML = cart.map(line => `
      <div class="cart-item">
        <span>${line.item_name} x ${line.quantity}</span>
        <span>
          $${money(line.price * line.quantity)}
          <button data-id="${line.item_id}" data-delta="-1">-</button>
          <button data-id="${line.item_id}" data-delta="1">+</button>
        </span>
      </div>
    `).join('');
    list.querySelectorAll('button').forEach(btn => {
      btn.addEventListener('click', () => changeQty(
        parseInt(btn.dataset.id, 10), parseInt(btn.dataset.delta, 10)
      ));
    });
  }
  const subtotal = cart.reduce((sum, c) => sum + c.price * c.quantity, 0);
  document.getElementById('cartSubtotal').textContent = money(subtotal);
}

// ---------------------------------------------------------------------
// Checkout: sp_place_order, then sp_complete_order (both via the API,
// which calls the real stored procedures - nothing here computes a
// total itself; the number shown after ordering comes back from MySQL).
// ---------------------------------------------------------------------
async function placeOrder() {
  const result = document.getElementById('orderResult');
  result.innerHTML = '';

  const customer_id = myCustomer ? myCustomer.customer_id : await resolveCustomer();
  if (!customer_id) { result.innerHTML = '<p class="err">Enter your customer ID or name at the top of the page first.</p>'; return; }
  if (!selectedOutlet) { result.innerHTML = '<p class="err">Pick an outlet first.</p>'; return; }
  if (!cart.length) { result.innerHTML = '<p class="err">Your cart is empty.</p>'; return; }

  const payload = {
    customer_id,
    schedule_id: selectedOutlet.schedule_id,
    order_datetime: document.getElementById('whenInput').value,
    payment_method: document.getElementById('paymentMethod').value,
    items: cart.map(c => ({ item_id: c.item_id, quantity: c.quantity })),
    promo_code: document.getElementById('promoCode').value || null,
  };

  const res = await fetch('/api/orders', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) { result.innerHTML = `<p class="err">${data.error}</p>`; return; }

  result.innerHTML = `
    <p class="ok">Order #${data.order_id} placed. Total (from the database): $${money(data.total_amount)}</p>
    <div class="control-row">
      ${payload.payment_method !== 'cash' ? `
      <label>Card brand
        <select id="cardBrand">
          <option value="visa">visa</option>
          <option value="mastercard">mastercard</option>
          <option value="amex">amex</option>
          <option value="discover">discover</option>
        </select>
      </label>` : ''}
      <label>Tip $ <input type="number" id="tipInput" value="0" min="0" step="0.5" style="width:70px"></label>
      <button id="completeBtn">Complete payment</button>
      <button id="cancelBtn" style="background:#6b6b6b">Cancel order</button>
    </div>
    <div id="receipt"></div>
  `;

  result.insertAdjacentHTML('beforeend', '<div id="liveTracker"></div>');
  startTracking(data.order_id, document.getElementById('liveTracker'));

  document.getElementById('completeBtn').addEventListener('click', () => completeOrder(data.order_id, payload.payment_method));
  document.getElementById('cancelBtn').addEventListener('click', () => cancelOrder(data.order_id));
}

// ---------------------------------------------------------------------
// Order tracking: GET /api/orders/<id> reads the order from MySQL. The
// status (placed / completed / cancelled) is stored; the ready time is an
// estimate made by the app (items + orders waiting ahead at the outlet).
// While an order is still 'placed' the card re-reads it every 5 seconds.
// ---------------------------------------------------------------------
let trackTimer = null;

function hhmm(iso) { return iso ? iso.slice(11, 16) : ''; }

function renderTracker(o) {
  const placed = o.status === 'placed', done = o.status === 'completed', cancelled = o.status === 'cancelled';
  const step = (label, state, sub) => `<li class="${state}"><span class="dot"></span><b>${label}</b><small>${sub || ''}</small></li>`;
  const steps = cancelled
    ? step('Placed', 'done', hhmm(o.order_datetime)) + step('Cancelled', 'cancelled', 'no charge')
    : step('Placed', 'done', hhmm(o.order_datetime))
      + step('Preparing', done ? 'done' : 'current', placed ? `${o.orders_ahead} order(s) ahead` : '')
      + step('Ready', done ? 'done' : '', done ? '' : `est. ${hhmm(o.est_ready_at)}`)
      + step('Picked up &amp; paid', done ? 'done' : '', done && o.payment ? hhmm(o.payment.paid_at) : '');
  const lines = o.lines.map(l => `<tr><td>${l.quantity} &times; ${l.item_name}</td><td>$${money(l.line_total)}</td></tr>`).join('');
  return `
    <div class="tracker">
      <div class="tracker-head">
        <span class="order-no">Order #${o.order_id}</span>
        <span class="status-pill ${o.status}">${o.status}</span>
      </div>
      <p class="hint">${o.outlet} &middot; ${o.order_datetime.slice(0, 10)} &middot; ${o.customer} &middot; ${o.payment_method}</p>
      <ol class="track-steps">${steps}</ol>
      ${placed ? `<p class="hint">Estimated ready in about ${o.prep_minutes} min (5 min + 2 per item + 3 per order ahead). The ready time is an estimate; the status comes from the database.</p>` : ''}
      <table class="tracker-lines">${lines}<tr><th>Total</th><th>$${money(o.total_amount)}</th></tr></table>
    </div>`;
}

async function loadTracker(order_id, box) {
  const res = await fetch(`/api/orders/${order_id}`);
  const data = await res.json();
  if (!res.ok) { box.innerHTML = `<p class="err">${data.error}</p>`; return null; }
  box.innerHTML = renderTracker(data);
  return data;
}

async function startTracking(order_id, box) {
  clearInterval(trackTimer);
  const o = await loadTracker(order_id, box);
  if (o && o.status === 'placed') {
    trackTimer = setInterval(async () => {
      const latest = await loadTracker(order_id, box);
      if (!latest || latest.status !== 'placed') clearInterval(trackTimer);
    }, 5000);
  }
}

async function completeOrder(order_id, payment_method) {
  const cardBrandEl = document.getElementById('cardBrand');
  const payload = {
    card_brand: cardBrandEl ? cardBrandEl.value : null,
    tip: parseFloat(document.getElementById('tipInput').value || '0'),
  };
  const res = await fetch(`/api/orders/${order_id}/complete`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
  });
  const data = await res.json();
  const receipt = document.getElementById('receipt');
  if (!res.ok) { receipt.innerHTML = `<p class="err">${data.error}</p>`; return; }
  receipt.innerHTML = `
    <p class="ok">Paid. Transaction ${data.transaction_ref}, amount $${money(data.amount)},
    tip $${money(data.tip_amount)}, status ${data.payment_status}.</p>
  `;
  cart = [];
  renderCart();
  const live = document.getElementById('liveTracker');
  if (live) startTracking(order_id, live);
}

async function cancelOrder(order_id) {
  const res = await fetch(`/api/orders/${order_id}/cancel`, { method: 'POST' });
  const data = await res.json();
  const receipt = document.getElementById('receipt');
  receipt.innerHTML = res.ok
    ? `<p class="ok">Order #${data.order_id} cancelled.</p>`
    : `<p class="err">${data.error}</p>`;
  const live = document.getElementById('liveTracker');
  if (live && res.ok) startTracking(order_id, live);
}

// ---------------------------------------------------------------------
document.addEventListener('DOMContentLoaded', () => {
  initMap();
  document.getElementById('searchBtn').addEventListener('click', runSearch);
  document.getElementById('placeOrderBtn').addEventListener('click', placeOrder);
  document.getElementById('trackBtn').addEventListener('click', () => {
    const id = parseInt(document.getElementById('trackInput').value, 10);
    const box = document.getElementById('trackResult');
    if (!id) { box.innerHTML = '<p class="err">Enter an order number.</p>'; return; }
    startTracking(id, box);
  });
  document.getElementById('customerQuery').addEventListener('blur', resolveCustomer);
  document.getElementById('mapStyleInput').addEventListener('change', applyMapStyle);
  document.getElementById('whenInput').addEventListener('change', applyMapStyle);
});
