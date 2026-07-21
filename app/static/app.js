const form = document.querySelector('#upload-form');
const input = document.querySelector('#audio');
const status = document.querySelector('#status');
const result = document.querySelector('#result');

input.addEventListener('change', () => {
  document.querySelector('#file-name').textContent = input.files[0]?.name || '选择会议录音';
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  status.textContent = '正在分离说话人、转写并校对，请稍候…';
  result.hidden = true;
  const response = await fetch('/api/meetings', { method: 'POST', body: new FormData(form) });
  const data = await response.json();
  if (!response.ok) {
    status.textContent = data.detail || '处理失败。';
    return;
  }
  status.textContent = `已完成，记录编号：${data.id}`;
  document.querySelector('#summary').textContent = data.summary;
  document.querySelector('#corrected').textContent = data.corrected_transcript;
  document.querySelector('#actions').replaceChildren(...data.action_items.map((item) => {
    const node = document.createElement('li');
    node.textContent = `${item.owner || '待确认'}：${item.task}${item.due ? `（${item.due}）` : ''}`;
    return node;
  }));
  document.querySelector('#transcript').replaceChildren(...data.transcript.map((item) => {
    const node = document.createElement('p');
    node.innerHTML = `<strong>${item.speaker}</strong><time>${formatTime(item.start_seconds)} - ${formatTime(item.end_seconds)}</time>${item.text}`;
    return node;
  }));
  result.hidden = false;
});

function formatTime(seconds) {
  const minutes = Math.floor(seconds / 60).toString().padStart(2, '0');
  return `${minutes}:${Math.floor(seconds % 60).toString().padStart(2, '0')}`;
}