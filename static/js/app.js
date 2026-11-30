const STORAGE_KEY = 'quizforge_history';

document.addEventListener('DOMContentLoaded', () => {
  checkApiHealth();
});

// Check if Gemini API is ready on backend
async function checkApiHealth() {
  const dot = document.getElementById('apiStatusDot');
  const text = document.getElementById('apiStatusText');
  if (!dot || !text) return;

  try {
    const res = await fetch('/api/health');
    const data = await res.json();

    if (data.status === 'ok' && data.api_key_configured) {
      dot.className = 'status-dot active';
      text.textContent = (data.provider || 'Groq') + ' API Ready';
    } else {
      dot.className = 'status-dot warning';
      text.textContent = 'Configure API Key';
    }
  } catch (err) {
    dot.className = 'status-dot';
    text.textContent = 'Backend Offline';
  }
}

// Modal controls
function openApiKeyModal() {
  const modal = document.getElementById('apiKeyModal');
  const notice = document.getElementById('apiKeyNotice');
  if (notice) notice.classList.add('hidden');
  if (modal) modal.classList.add('active');
  const input = document.getElementById('apiKeyInput');
  if (input) input.focus();
}

function closeApiKeyModal() {
  const modal = document.getElementById('apiKeyModal');
  if (modal) modal.classList.remove('active');
}

async function saveApiKey() {
  const input = document.getElementById('apiKeyInput');
  const btn = document.getElementById('saveKeyBtn');

  const key = input.value.trim();
  if (!key) {
    showModalNotice("Please enter a valid Groq API key.", "danger");
    return;
  }

  btn.disabled = true;
  btn.textContent = "Verifying...";

  try {
    const res = await fetch('/api/save-key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: key })
    });
    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.error || "Failed to verify key.");
    }

    showModalNotice("Key verified and saved!", "success");
    checkApiHealth();
    setTimeout(() => {
      closeApiKeyModal();
      input.value = '';
    }, 1200);

  } catch (err) {
    showModalNotice(err.message, "danger");
  } finally {
    btn.disabled = false;
    btn.textContent = "Save & Verify";
  }
}

function showModalNotice(msg, type) {
  const notice = document.getElementById('apiKeyNotice');
  if (!notice) return;
  notice.textContent = msg;
  notice.className = `alert alert-${type}`;
  notice.classList.remove('hidden');
}

// Quiz history storage helpers
function getQuizHistory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch (e) {
    console.error("Error reading quiz history:", e);
    return [];
  }
}

function saveQuizToHistory(result) {
  try {
    const history = getQuizHistory();
    history.unshift(result);
    // keep latest 50
    if (history.length > 50) history.pop();
    localStorage.setItem(STORAGE_KEY, JSON.stringify(history));
  } catch (e) {
    console.error("Error saving quiz history:", e);
  }
}

function deleteQuizHistoryItem(id, event) {
  if (event) event.stopPropagation();
  if (!confirm("Delete this quiz from your history?")) return;

  const history = getQuizHistory().filter(item => item.id !== id);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(history));

  loadDashboardStats();
  loadDashboardHistory();
}

function clearAllHistory() {
  if (!confirm("Clear your entire quiz history? This cannot be undone.")) return;
  localStorage.removeItem(STORAGE_KEY);
  loadDashboardStats();
  loadDashboardHistory();
}

// Dashboard statistics
function loadDashboardStats() {
  const history = getQuizHistory();
  const totalQuizzesEl = document.getElementById('statTotalQuizzes');
  const totalQuestionsEl = document.getElementById('statTotalQuestions');
  const avgScoreEl = document.getElementById('statAvgScore');
  const totalCorrectEl = document.getElementById('statTotalCorrect');

  if (!totalQuizzesEl) return;

  const totalQuizzes = history.length;
  let totalQuestions = 0;
  let totalCorrect = 0;

  history.forEach(item => {
    totalQuestions += (item.total_questions || (item.questions ? item.questions.length : 0));
    totalCorrect += (item.score || 0);
  });

  const avgScore = totalQuestions > 0 ? Math.round((totalCorrect / totalQuestions) * 100) : 0;

  totalQuizzesEl.textContent = totalQuizzes.toLocaleString();
  totalQuestionsEl.textContent = totalQuestions.toLocaleString();
  avgScoreEl.textContent = `${avgScore}%`;
  totalCorrectEl.textContent = totalCorrect.toLocaleString();
}

// Render history cards on home dashboard
function loadDashboardHistory() {
  const listEl = document.getElementById('historyList');
  const emptyEl = document.getElementById('emptyHistoryState');
  const actionsEl = document.getElementById('historyActions');

  if (!listEl) return;

  const history = getQuizHistory();

  if (history.length === 0) {
    listEl.innerHTML = '';
    if (emptyEl) emptyEl.classList.remove('hidden');
    if (actionsEl) actionsEl.classList.add('hidden');
    return;
  }

  if (emptyEl) emptyEl.classList.add('hidden');
  if (actionsEl) actionsEl.classList.remove('hidden');

  listEl.innerHTML = '';

  history.forEach(item => {
    const totalQ = item.total_questions || (item.questions ? item.questions.length : 0);
    const score = item.score !== undefined ? item.score : 0;
    const percentage = totalQ > 0 ? Math.round((score / totalQ) * 100) : 0;

    let percentClass = 'high';
    if (percentage < 60) percentClass = 'low';
    else if (percentage < 80) percentClass = 'med';

    const diff = (item.difficulty || 'Medium').toLowerCase();
    const formattedDate = formatDate(item.date || item.createdAt);

    const row = document.createElement('div');
    row.className = 'history-item';
    row.innerHTML = `
      <div class="history-info">
        <div>
          <div class="history-title">${escapeAppHtml(item.title || 'Practice Quiz')}</div>
          <div class="history-meta">
            <span class="badge badge-${diff}">${escapeAppHtml(item.difficulty || 'Medium')}</span>
            <span>&bull;</span>
            <span>${totalQ} Questions</span>
            <span>&bull;</span>
            <span>${formattedDate}</span>
          </div>
        </div>
      </div>

      <div class="history-score">
        <div class="score-text">${score}/${totalQ}</div>
        <div class="score-percent ${percentClass}">${percentage}% Score</div>
      </div>

      <div class="history-actions">
        <a href="/results?id=${encodeURIComponent(item.id)}" class="btn btn-secondary btn-sm" title="View Review">
          Review
        </a>
        <button onclick="retakeFromHistory('${escapeAppHtml(item.id)}')" class="btn btn-outline btn-sm" title="Retake Quiz">
          Retake
        </button>
        <button onclick="deleteQuizHistoryItem('${escapeAppHtml(item.id)}', event)" class="btn btn-ghost btn-sm btn-danger-ghost" title="Delete">
          &times;
        </button>
      </div>
    `;

    listEl.appendChild(row);
  });

  if (window.lucide) {
    lucide.createIcons();
  }
}

function retakeFromHistory(id) {
  const history = getQuizHistory();
  const quiz = history.find(item => item.id === id);
  if (!quiz) return;

  const activeQuiz = {
    id: 'quiz_' + Date.now(),
    title: quiz.title,
    difficulty: quiz.difficulty,
    total_questions: quiz.total_questions || quiz.questions.length,
    questions: quiz.questions,
    createdAt: new Date().toISOString()
  };

  sessionStorage.setItem('quizforge_active_quiz', JSON.stringify(activeQuiz));
  window.location.href = '/quiz';
}

function formatDate(isoStr) {
  if (!isoStr) return 'Recently';
  try {
    const d = new Date(isoStr);
    return d.toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric'
    });
  } catch (e) {
    return 'Recently';
  }
}

function escapeAppHtml(text) {
  if (!text) return '';
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
