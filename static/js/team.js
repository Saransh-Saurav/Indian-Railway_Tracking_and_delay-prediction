// Shared by the AI tabs: shows each agent's step as soon as the server sends it
const AGENTS = {
  train: ['🚆', 'Live status'], chief: ['🕵️', 'Chief'], coaches: ['🔗', 'Coach agent'], track: ['🛤️', 'Track agent'],
  weather: ['🌫️', 'Weather agent'], notices: ['📢', 'Notice agent'], history: ['📈', 'History agent (ML)'], skeptic: ['🤨', 'Skeptic'],
  route: ['🗺️', 'Route agent'], listener: ['👂', 'Listener'], risk: ['⏱️', 'Risk agent (ML)'], comfort: ['💺', 'Comfort agent'],
  planner: ['🧭', 'Planner'], critic: ['🤨', 'Critic'],
};

function stepCard(step) {
  const [icon, name] = AGENTS[step.agent];
  return `<div class="step by-${step.agent}"><span>${icon}</span><div><b>${name}</b>${step.convinced === false ? ' <em>objects</em>' : ''}<br>${step.text}</div></div>`;
}

// `cards` holds the drawing of a team's last step, such as { verdict: verdictCard }
async function runTeam(button, result, url, cards) {
  button.disabled = true;
  result.innerHTML = '<div class="steps"></div><div class="working"><div class="spinner"></div> The team is working…</div>';
  const show = html => result.firstChild.insertAdjacentHTML('beforeend', html);
  try {
    const reply = await fetch(url);
    const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
    let text = '';
    for (let part; !(part = await reader.read()).done;) {
      text += part.value;
      const lines = text.split('\n');
      text = lines.pop(); // the last line may still be incomplete
      for (const line of lines.filter(Boolean)) {
        const step = parseSafe(line);
        show(step.error ? errBox('The team stopped', step.error) : (cards[step.agent] || stepCard)(step));
      }
    }
  } catch {
    show(errBox('Something went wrong', 'The connection was lost. Please try again.'));
  } finally {
    result.lastChild.remove();
    button.disabled = false;
  }
}
