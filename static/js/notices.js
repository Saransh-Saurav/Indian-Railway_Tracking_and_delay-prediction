// Official notices: cancelled, diverted and rescheduled trains. Used by its own tab and by the train search
const NOTICE_KINDS = {
  CANCELLED: 'Cancelled', PARTIALLY_CANCELLED: 'Partly cancelled', DIVERTED: 'Diverted', RESCHEDULED: 'Rescheduled', MULTIPLE: 'Several changes',
};
let notices; // loaded once per visit

function loadNotices() {
  notices ??= getJSON('/api/notices').catch(err => { notices = null; throw err; });
  return notices;
}

const noticeTag = n => `<span class="notice ${n.kind}">${NOTICE_KINDS[n.kind] || n.kind}</span>`;

async function showNotices(kind = 'CANCELLED') {
  const result = $('notice-result');
  if (!notices) result.innerHTML = '<div class="working"><div class="spinner"></div> Loading official notices…</div>';
  try {
    const all = await loadNotices();
    const query = $('noticeSearch').value.trim().toLowerCase();
    const found = all.filter(n => `${n.train} ${n.name}`.toLowerCase().includes(query));
    const shown = found.filter(n => n.kind === kind);
    result.innerHTML = `
      <div class="notice-kinds">${Object.entries(NOTICE_KINDS).map(([key, name]) => `
        <button aria-pressed="${key === kind}" onclick="showNotices('${key}')">${name} <b>${found.filter(n => n.kind === key).length}</b></button>`).join('')}</div>
      <ul class="notice-list">${shown.map(n => `
        <li><strong>${n.train} ${n.name}</strong> <small>starts ${dayOf(n.day, { day: 'numeric', month: 'short', weekday: 'short' })}</small><p>${n.text}</p></li>`).join('') || '<li>No trains here.</li>'}</ul>`;
    $('noticeSearch').oninput = () => showNotices(kind);
  } catch (err) {
    result.innerHTML = errBox('Something went wrong', err.message);
  }
}
