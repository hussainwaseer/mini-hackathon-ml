# QuizForge

A web app that turns lecture notes and study materials into multiple-choice quizzes using Google's Gemini API. Built for the Semester 5 Mini Hackathon (ML / Web track).

---

## What It Does

QuizForge takes raw notes (pasted text or uploaded `.pdf` / `.txt` files), extracts the core concepts, and generates a structured interactive quiz. It's meant to help students test their understanding right after a lecture or revision session.

### Key Features
- **Flexible Notes Input**: Paste text directly or upload PDF / TXT files (parsed via `pypdf`).
- **Quiz Customization**: Choose 5, 10, or 15 questions, pick difficulty (Easy / Medium / Hard), and set an optional topic title.
- **Interactive Quiz Player**:
  - One question at a time with clean options (A, B, C, D).
  - Keyboard shortcuts (`1`-`4` or `A`-`D` to select, `Left`/`Right` arrows to navigate).
  - Question jump dots, elapsed timer, and unanswered warning modal.
- **Detailed Results & Review**:
  - Instant score, accuracy percentage, and time taken.
  - Question-by-question breakdown showing what you picked vs. the right answer.
  - Explanations for why each answer is correct based on the notes.
  - Option to retake the same quiz or generate a new one.
- **Dashboard & History**:
  - Tracks total quizzes taken, questions answered, and average score in `localStorage`.
  - Review past quiz attempts or retake them anytime.

---

## Tech Stack

- **Backend**: Python 3.10+, Flask
- **LLM / AI**: Google Gemini API via `google-genai` SDK
- **File Parsing**: `pypdf` for extracting text from PDFs
- **Frontend**: Vanilla HTML5, CSS3, JavaScript (no heavy frontend frameworks needed)
- **Icons**: Lucide Icons

---

## Project Structure

```text
├── app.py                  # Main Flask app, API routes & Gemini integration
├── requirements.txt        # Python dependencies
├── .env.example            # Example environment variables
├── sample_notes.txt        # Sample notes for testing
├── sample_notes.pdf        # Sample PDF notes for testing
├── test_quizforge.py       # Basic test suite
├── templates/
│   ├── base.html           # Layout shell, navbar & API key modal
│   ├── index.html          # Dashboard & history
│   ├── create.html         # Notes input & quiz settings
│   ├── quiz.html           # Quiz interface
│   └── results.html        # Score & explanation review
└── static/
    ├── css/style.css       # App styling & dark-modern theme
    └── js/
        ├── app.js          # History, stats & global helpers
        └── quiz.js         # Quiz runner logic, timer & shortcuts
```

---

## Getting Started

### 1. Prerequisites
- Python 3.10 or higher
- A Google Gemini API key (from [Google AI Studio](https://aistudio.google.com/app/apikey))

### 2. Installation
Clone the repository and install dependencies:
```bash
git clone <repo-url>
cd "mini hackathon ml"
pip install -r requirements.txt
```

### 3. Environment Setup
Copy the example env file and add your Gemini API key:
```bash
cp .env.example .env
```
Inside `.env`:
```env
GEMINI_API_KEY=your_gemini_api_key_here
PORT=5000
```
*(You can also set or change the API key directly in the web app UI using the key icon in the navbar).*

### 4. Run the Server
```bash
python app.py
```
Then open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

---

## Running Tests
To verify routes, text extraction, and quiz validation logic:
```bash
python test_quizforge.py
```
