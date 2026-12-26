
let selectedSubject = "";
let currentView = "notes";
let quizQuestions = [];
let currentQuestion = 0;
let score = 0;
let answered = false;

const content = document.getElementById("content");

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;",
  '"': "&quot;", "'": "&#39;"
}[c]));

async function load() {
  document.getElementById("list-title").textContent =
    selectedSubject
      ? selectedSubject + (currentView === "notes" ? " Notes" : " Quiz")
      : "Latest notes";

  if (currentView === "notes") {
    await loadMaterials();
  } else {
    await loadQuizzes();
  }
}

async function loadMaterials() {
  content.innerHTML = '<p class="muted">Loading notes...</p>';

  try {
    const url = "/api/materials" +
      (selectedSubject ? "?subject=" + encodeURIComponent(selectedSubject) : "");

    const response = await fetch(url);
    if (!response.ok) throw new Error("Could not load materials.");

    const materials = await response.json();

    if (!materials.length) {
      content.innerHTML = '<p class="muted">No notes available yet.</p>';
      return;
    }

    content.innerHTML = materials.map(item => `
      <article class="quiz-card">
        <h3>${esc(item.title)}</h3>
        <p class="muted">${esc(item.subject)} · ${esc(item.grade)}</p>
        ${item.body ? `<p>${esc(item.body).replace(/\n/g, "<br>")}</p>` : ""}
        ${item.file_name ? `
          <p><a href="/files/${encodeURIComponent(item.file_name)}" target="_blank">
            Open attached material
          </a></p>` : ""}
      </article>
    `).join("");

  } catch (error) {
    content.innerHTML = `<p class="muted">${esc(error.message)}</p>`;
  }
}

async function loadQuizzes() {
  if (!selectedSubject) {
    content.innerHTML = '<p class="muted">Choose a subject to start a quiz.</p>';
    return;
  }

  content.innerHTML = '<p class="muted">Loading questions...</p>';

  try {
    const response = await fetch(
      "/api/quizzes?subject=" + encodeURIComponent(selectedSubject)
    );

    if (!response.ok) throw new Error("Could not load questions.");

    quizQuestions = await response.json();

    if (!quizQuestions.length) {
      content.innerHTML = '<p class="muted">No questions available.</p>';
      return;
    }

    currentQuestion = 0;
    score = 0;
    showQuestion();

  } catch (error) {
    content.innerHTML = `<p class="muted">${esc(error.message)}</p>`;
  }
}

function showQuestion() {
  answered = false;

  const q = quizQuestions[currentQuestion];
  const letters = ["A", "B", "C", "D"];

  content.innerHTML = `
    <article class="quiz-card">
      <div class="difficulty">
        Question ${currentQuestion + 1} of ${quizQuestions.length}
        · ${esc(q.difficulty)}
      </div>

      <h3>${esc(q.question)}</h3>

      <div class="quiz-options">
        ${letters.map(letter => `
          <button class="quiz-option" data-answer="${letter}">
            <strong>${letter}.</strong> ${esc(q[letter.toLowerCase()])}
          </button>
        `).join("")}
      </div>

      <div id="feedback" class="quiz-feedback"></div>
      <div id="explanation" class="quiz-explanation"></div>
      <div class="quiz-actions" id="quiz-actions"></div>
    </article>
  `;

  content.querySelectorAll(".quiz-option").forEach(button => {
    button.addEventListener("click", () => checkAnswer(button.dataset.answer));
  });
}

async function checkAnswer(choice) {
  if (answered) return;
  answered = true;

  const q = quizQuestions[currentQuestion];
  const feedback = document.getElementById("feedback");
  const explanation = document.getElementById("explanation");

  content.querySelectorAll(".quiz-option").forEach(button => {
    button.disabled = true;
  });

  feedback.textContent = "Checking answer...";

  try {
    const response = await fetch("/api/check-answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: q.id, answer: choice })
    });

    const result = await response.json();

    if (!response.ok) throw new Error(result.error || "Checking failed.");

    if (result.correct) {
      score++;
      feedback.textContent = "Correct! ✅";
    } else {
      feedback.textContent = "Incorrect. ❌ Correct answer: " +
        result.correct_answer;
    }

    content.querySelectorAll(".quiz-option").forEach(button => {
      if (button.dataset.answer === result.correct_answer) {
        button.classList.add("correct");
      } else if (button.dataset.answer === choice) {
        button.classList.add("incorrect");
      }
    });

    explanation.style.display = "block";
    explanation.innerHTML =
      "<strong>Explanation:</strong> " + esc(result.explanation || "No explanation available.");

    document.getElementById("quiz-actions").innerHTML = `
      <button id="next-question">
        ${currentQuestion === quizQuestions.length - 1 ? "Finish quiz" : "Next question"}
      </button>
    `;

    document.getElementById("next-question").addEventListener("click", nextQuestion);

  } catch (error) {
    answered = false;
    feedback.textContent = error.message;
  }
}

function nextQuestion() {
  currentQuestion++;

  if (currentQuestion < quizQuestions.length) {
    showQuestion();
  } else {
    showResult();
  }
}

function showResult() {
  const percentage = Math.round(score / quizQuestions.length * 100);

  content.innerHTML = `
    <div class="quiz-result">
      <h2>Quiz completed! 🎉</h2>
      <div class="score">${score} / ${quizQuestions.length}</div>
      <h3>${percentage}%</h3>
      <p>You answered ${score} questions correctly.</p>
      <button id="retry-quiz">Try again</button>
    </div>
  `;

  document.getElementById("retry-quiz").addEventListener("click", loadQuizzes);
}

// Switch between Notes and Quizzes
document.querySelectorAll(".tab").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(tab =>
      tab.classList.remove("active")
    );

    button.classList.add("active");
    currentView = button.dataset.view;
    load();
  });
});

// Select a subject
document.querySelectorAll(".subject").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".subject").forEach(subject =>
      subject.classList.remove("active")
    );

    button.classList.add("active");
    selectedSubject = button.dataset.subject;
    load();
  });
});

// Initial page
load();
