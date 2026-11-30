let activeQuiz = null;
let currentQuestionIndex = 0;
let userAnswers = {};
let timerSeconds = 0;
let timerInterval = null;

document.addEventListener('DOMContentLoaded', () => {
  initQuiz();
});

function initQuiz() {
  const raw = sessionStorage.getItem('quizforge_active_quiz');
  if (!raw) {
    alert("No active quiz found. Please generate a quiz first.");
    window.location.href = '/create';
    return;
  }

  try {
    activeQuiz = JSON.parse(raw);
  } catch (e) {
    console.error("Failed to parse quiz data:", e);
    window.location.href = '/create';
    return;
  }

  if (!activeQuiz.questions || activeQuiz.questions.length === 0) {
    alert("Quiz data is empty. Please generate a new quiz.");
    window.location.href = '/create';
    return;
  }

  // Set quiz header details
  document.getElementById('quizTitle').textContent = activeQuiz.title || 'Practice Quiz';
  const badge = document.getElementById('quizDifficultyBadge');
  const diff = activeQuiz.difficulty || 'Medium';
  badge.textContent = diff;
  badge.className = `badge badge-${diff.toLowerCase()}`;

  // Start quiz timer
  timerSeconds = 0;
  startTimer();

  renderQuestionDots();
  renderQuestion(0);
  setupKeyboardShortcuts();
}

function startTimer() {
  if (timerInterval) clearInterval(timerInterval);
  const timerEl = document.getElementById('timerText');

  timerInterval = setInterval(() => {
    timerSeconds++;
    const mins = Math.floor(timerSeconds / 60);
    const secs = timerSeconds % 60;
    timerEl.textContent = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }, 1000);
}

function renderQuestionDots() {
  const container = document.getElementById('questionDots');
  container.innerHTML = '';

  activeQuiz.questions.forEach((_, idx) => {
    const dot = document.createElement('div');
    dot.className = 'dot';
    dot.textContent = idx + 1;
    dot.id = `dot_${idx}`;
    dot.onclick = () => jumpToQuestion(idx);
    container.appendChild(dot);
  });
}

function updateDotsState() {
  activeQuiz.questions.forEach((_, idx) => {
    const dot = document.getElementById(`dot_${idx}`);
    if (!dot) return;

    dot.classList.remove('active', 'answered');
    if (idx === currentQuestionIndex) {
      dot.classList.add('active');
    }
    if (userAnswers[idx] !== undefined) {
      dot.classList.add('answered');
    }
  });
}

function renderQuestion(index) {
  currentQuestionIndex = index;
  const q = activeQuiz.questions[index];
  const total = activeQuiz.questions.length;

  // Update progress bar & label
  document.getElementById('progressQuestionCount').textContent = `Question ${index + 1} of ${total}`;
  const pct = Math.round(((index + 1) / total) * 100);
  document.getElementById('progressPercent').textContent = `${pct}% Progress`;
  document.getElementById('progressBar').style.width = `${pct}%`;

  document.getElementById('currentQuestionBadge').textContent = `Question ${index + 1}`;
  document.getElementById('questionText').textContent = q.question;

  // Render options A, B, C, D
  const listEl = document.getElementById('optionsList');
  listEl.innerHTML = '';

  const currentSelection = userAnswers[index];

  q.options.forEach((optText, optIdx) => {
    const letter = String.fromCharCode(65 + optIdx);
    const isSelected = currentSelection === optText;

    const optDiv = document.createElement('div');
    optDiv.className = `option-item ${isSelected ? 'selected' : ''}`;
    optDiv.onclick = () => selectOption(optText);

    optDiv.innerHTML = `
      <div class="option-badge">${letter}</div>
      <div class="option-label">${escapeHtml(optText)}</div>
    `;

    listEl.appendChild(optDiv);
  });

  // Prev / Next button states
  const prevBtn = document.getElementById('prevBtn');
  prevBtn.disabled = index === 0;

  const nextBtn = document.getElementById('nextBtn');
  if (index === total - 1) {
    nextBtn.innerHTML = `<span>Submit Quiz</span> <i data-lucide="check" style="width: 16px; height: 16px;"></i>`;
  } else {
    nextBtn.innerHTML = `<span>Next</span> <i data-lucide="chevron-right" style="width: 16px; height: 16px;"></i>`;
  }

  updateDotsState();

  if (window.lucide) {
    lucide.createIcons();
  }
}

function selectOption(optText) {
  userAnswers[currentQuestionIndex] = optText;
  renderQuestion(currentQuestionIndex);
}

function prevQuestion() {
  if (currentQuestionIndex > 0) {
    renderQuestion(currentQuestionIndex - 1);
  }
}

function nextOrSubmit() {
  const total = activeQuiz.questions.length;
  if (currentQuestionIndex < total - 1) {
    renderQuestion(currentQuestionIndex + 1);
  } else {
    attemptSubmitQuiz();
  }
}

function jumpToQuestion(idx) {
  if (idx >= 0 && idx < activeQuiz.questions.length) {
    renderQuestion(idx);
  }
}

// Warn if questions are left unanswered
function attemptSubmitQuiz() {
  const total = activeQuiz.questions.length;
  const answeredCount = Object.keys(userAnswers).length;

  if (answeredCount < total) {
    const unanswered = total - answeredCount;
    document.getElementById('incompleteMessage').textContent =
      `You still have ${unanswered} unanswered question${unanswered > 1 ? 's' : ''}. Do you want to submit anyway?`;
    document.getElementById('incompleteModal').classList.add('active');
  } else {
    finishQuizAndScore();
  }
}

function closeIncompleteModal() {
  document.getElementById('incompleteModal').classList.remove('active');
}

function forceSubmitQuiz() {
  closeIncompleteModal();
  finishQuizAndScore();
}

function finishQuizAndScore() {
  if (timerInterval) clearInterval(timerInterval);

  let score = 0;
  activeQuiz.questions.forEach((q, idx) => {
    if (userAnswers[idx] === q.correct_answer) {
      score++;
    }
  });

  const mins = Math.floor(timerSeconds / 60);
  const secs = timerSeconds % 60;
  const timeFormatted = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;

  const resultData = {
    id: activeQuiz.id || ('quiz_' + Date.now()),
    title: activeQuiz.title,
    difficulty: activeQuiz.difficulty,
    total_questions: activeQuiz.questions.length,
    score: score,
    percentage: Math.round((score / activeQuiz.questions.length) * 100),
    time_taken: timeFormatted,
    user_answers: userAnswers,
    questions: activeQuiz.questions,
    createdAt: new Date().toISOString()
  };

  // persist to history
  if (typeof saveQuizToHistory === 'function') {
    saveQuizToHistory(resultData);
  } else {
    try {
      const history = JSON.parse(localStorage.getItem('quizforge_history') || '[]');
      history.unshift(resultData);
      localStorage.setItem('quizforge_history', JSON.stringify(history));
    } catch (e) {
      console.error("Error saving history:", e);
    }
  }

  sessionStorage.setItem('quizforge_last_result', JSON.stringify(resultData));
  window.location.href = '/results';
}

// Keyboard shortcuts: 1-4 or A-D to select, arrows to navigate
function setupKeyboardShortcuts() {
  document.addEventListener('keydown', (e) => {
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

    if (e.key === 'ArrowLeft') {
      prevQuestion();
    } else if (e.key === 'ArrowRight') {
      nextOrSubmit();
    } else if (['1', '2', '3', '4'].includes(e.key)) {
      const optIdx = parseInt(e.key) - 1;
      const q = activeQuiz.questions[currentQuestionIndex];
      if (q && q.options[optIdx]) {
        selectOption(q.options[optIdx]);
      }
    } else if (['a', 'b', 'c', 'd', 'A', 'B', 'C', 'D'].includes(e.key)) {
      const charMap = { 'a': 0, 'b': 1, 'c': 2, 'd': 3 };
      const optIdx = charMap[e.key.toLowerCase()];
      const q = activeQuiz.questions[currentQuestionIndex];
      if (q && q.options[optIdx]) {
        selectOption(q.options[optIdx]);
      }
    }
  });
}

function escapeHtml(text) {
  if (!text) return '';
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
