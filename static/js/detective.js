// AI Detective tab: shows each agent's step as soon as the server sends it
const AGENTS = {
  train: ['🚆', 'Live status'], chief: ['🕵️', 'Chief'], coaches: ['🔗', 'Coach agent'], track: ['🛤️', 'Track agent'],
  weather: ['🌫️', 'Weather agent'], notices: ['📢', 'Notice agent'], history: ['📈', 'History agent (ML)'], skeptic: ['🤨', 'Skeptic'],
};

function stepCard(step) {
  if (step.agent === 'verdict') {
    const late = step.delay_minutes;
    return `
      <div class="verdict">
        <small>VERDICT · ${step.confidence} confidence · ${step.cause}</small>
        <strong>${late > 0 ? `About ${late} min late` : 'Expected on time'}</strong>
        <div>Planned ${step.planned} → expected around <b>${step.expected}</b></div>
        <p>${step.explanation}</p>
        <p><b>Advice:</b> ${step.advice}</p>
        <small>This is an estimate. The railway can use other coaches or make up time, so check the official status before you change your plans.</small>
      </div>`;
  }
  const [icon, name] = AGENTS[step.agent];
  return `<div class="step by-${step.agent}"><span>${icon}</span><div><b>${name}</b>${step.convinced === false ? ' <em>objects</em>' : ''}<br>${step.text}</div></div>`;
}

async function startCase() {
  const result = $('detective-result');
  const train = $('detectiveTrainInput').value.match(/\d{4,5}/)?.[0];
  const station = $('detectiveStationCode').value;
  if (!train || !station) { result.innerHTML = errBox('Missing details', 'Please pick a train and your boarding station.'); return; }
  const button = $('detectiveBtn');
  button.disabled = true;
  result.innerHTML = '<div class="steps"></div><div class="working"><div class="spinner"></div> The team is working…</div>';
  const show = html => result.firstChild.insertAdjacentHTML('beforeend', html);
  try {
    const reply = await fetch(`/api/detective?train=${train}&station=${station}&date=${$('detectiveDate').value}`);
    const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
    let text = '';
    for (let part; !(part = await reader.read()).done;) {
      text += part.value;
      const lines = text.split('\n');
      text = lines.pop(); // the last line may still be incomplete
      for (const line of lines.filter(Boolean)) {
        const step = parseSafe(line);
        show(step.error ? errBox('The case is closed', step.error) : stepCard(step));
      }
    }
  } catch {
    show(errBox('Something went wrong', 'The connection was lost. Please try again.'));
  } finally {
    result.lastChild.remove();
    button.disabled = false;
  }
}
