import os
import json
import re
import io
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv
import pypdf
from google import genai
from google.genai import types
from google.genai.errors import APIError

load_dotenv()

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20MB limit


def get_gemini_client():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    try:
        return genai.Client(api_key=key)
    except Exception as e:
        app.logger.error(f"Error creating Gemini client: {e}")
        return None


# Page routes
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/create")
def create():
    return render_template("create.html")


@app.route("/quiz")
def quiz():
    return render_template("quiz.html")


@app.route("/results")
def results():
    return render_template("results.html")


# API endpoints
@app.route("/api/health", methods=["GET"])
def health():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return jsonify({
        "status": "ok",
        "service": "QuizForge AI Backend",
        "api_key_configured": bool(key),
        "version": "1.0.0"
    })


@app.route("/api/extract-text", methods=["POST"])
def extract_text():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"error": "Empty filename"}), 400

    filename = file.filename
    ext = os.path.splitext(filename)[1].lower()

    if ext not in [".txt", ".pdf"]:
        return jsonify({"error": "Please upload a .txt or .pdf file."}), 400

    try:
        extracted_text = ""
        raw_bytes = file.read()

        if ext == ".txt":
            # try utf-8 first, fallback to latin-1
            try:
                extracted_text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                extracted_text = raw_bytes.decode("latin-1", errors="replace")

        elif ext == ".pdf":
            pdf_stream = io.BytesIO(raw_bytes)
            reader = pypdf.PdfReader(pdf_stream)

            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception:
                    return jsonify({"error": "PDF is password protected and cannot be read."}), 400

            pages = []
            for page in reader.pages:
                text = page.extract_text() or ""
                if text.strip():
                    pages.append(text.strip())

            extracted_text = "\n\n".join(pages)

        extracted_text = extracted_text.strip()
        if not extracted_text:
            return jsonify({"error": "Could not extract any readable text from this file."}), 400

        words = extracted_text.split()
        return jsonify({
            "success": True,
            "filename": filename,
            "text": extracted_text,
            "word_count": len(words),
            "char_count": len(extracted_text)
        })

    except Exception as e:
        app.logger.error(f"Error extracting text from {filename}: {e}")
        return jsonify({"error": f"Failed to extract text: {str(e)}"}), 500


@app.route("/api/generate-quiz", methods=["POST"])
def generate_quiz():
    data = request.get_json(silent=True) or {}
    notes = data.get("notes", "").strip()
    num_questions = int(data.get("num_questions", 5))
    difficulty = str(data.get("difficulty", "Medium")).strip().capitalize()
    topic = str(data.get("topic", "")).strip()

    # validations
    if not notes:
        return jsonify({"error": "Please paste or upload your study notes first."}), 400

    if len(notes.split()) < 15:
        return jsonify({"error": "Notes are too short. Please provide at least 15-20 words."}), 400

    if num_questions not in [5, 10, 15]:
        num_questions = 5

    if difficulty not in ["Easy", "Medium", "Hard"]:
        difficulty = "Medium"

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return jsonify({
            "error": "Gemini API key is not configured. Please add GEMINI_API_KEY to your .env file or Settings.",
            "code": "MISSING_API_KEY"
        }), 500

    client = get_gemini_client()
    if not client:
        return jsonify({"error": "Could not initialize Gemini client. Check your API key."}), 500

    topic_context = f"Topic: {topic}\n" if topic else ""
    prompt = f"""Create a multiple-choice quiz based directly on the study notes below.

Target Difficulty: {difficulty}
Number of Questions: {num_questions}
{topic_context}
Notes:
\"\"\"
{notes[:30000]}
\"\"\"

Requirements:
1. Base all questions, choices, and explanations strictly on the notes above. Do not hallucinate outside facts.
2. Generate exactly {num_questions} questions.
3. Each question must have exactly 4 choices in "options".
4. "correct_answer" must match one of the 4 options verbatim.
5. Provide a short explanation for why the answer is correct based on the notes.
6. Return only valid JSON adhering to this schema:
{{
  "title": "Short descriptive quiz title",
  "questions": [
    {{
      "question": "Question text?",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct_answer": "Option A",
      "explanation": "Why this answer is correct",
      "difficulty": "{difficulty}"
    }}
  ]
}}"""

    # model fallback list
    configured_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    models_to_try = [configured_model, "gemini-1.5-flash"]
    models_to_try = list(dict.fromkeys(models_to_try))
    last_error = None

    for model_name in models_to_try:
        try:
            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.3,
            )
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config
            )

            raw_text = response.text or ""
            # strip markdown backticks if any
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.MULTILINE)
            raw_text = re.sub(r"\s*```$", "", raw_text.strip(), flags=re.MULTILINE)

            quiz_data = json.loads(raw_text)
            validated = validate_and_clean_quiz_data(quiz_data, num_questions, difficulty)
            if validated:
                return jsonify(validated)

        except APIError as e:
            app.logger.warning(f"Gemini API error with {model_name}: {e}")
            last_error = str(e)
            continue
        except json.JSONDecodeError as e:
            app.logger.warning(f"Failed to parse JSON from {model_name}: {e}")
            last_error = "Model returned malformed JSON response."
            continue
        except Exception as e:
            app.logger.warning(f"Quiz generation error with {model_name}: {e}")
            last_error = str(e)
            continue

    err_msg = f"Gemini API Error: {last_error or 'Failed to generate quiz.'}"
    if "API_KEY_INVALID" in str(last_error) or "403" in str(last_error):
        err_msg = "Invalid Gemini API key. Please check your key in .env or the Settings menu."
    elif "RESOURCE_EXHAUSTED" in str(last_error) or "429" in str(last_error):
        err_msg = "Gemini API rate limit reached. Please wait a minute and try again."

    return jsonify({"error": err_msg}), 502


@app.route("/api/save-key", methods=["POST"])
def save_key():
    data = request.get_json(silent=True) or {}
    api_key = data.get("api_key", "").strip()
    if not api_key:
        return jsonify({"error": "API Key cannot be empty."}), 400

    # test key before persisting
    try:
        test_client = genai.Client(api_key=api_key)
        test_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        test_client.models.generate_content(
            model=test_model,
            contents="ping",
            config=types.GenerateContentConfig(max_output_tokens=5)
        )
    except Exception as e:
        return jsonify({"error": f"Invalid Gemini API Key or verification failed: {str(e)}"}), 400

    os.environ["GEMINI_API_KEY"] = api_key

    # update .env file
    try:
        env_path = os.path.join(os.path.dirname(__file__), ".env")
        lines = []
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

        saved = False
        new_lines = []
        for line in lines:
            if line.startswith("GEMINI_API_KEY="):
                new_lines.append(f"GEMINI_API_KEY={api_key}\n")
                saved = True
            else:
                new_lines.append(line)
        if not saved:
            new_lines.append(f"GEMINI_API_KEY={api_key}\n")

        with open(env_path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
    except Exception as e:
        app.logger.warning(f"Could not update .env file: {e}")

    return jsonify({"success": True, "message": "Gemini API key saved and verified!"})


def validate_and_clean_quiz_data(data, expected_count, difficulty):
    if not isinstance(data, dict):
        return None

    title = data.get("title", "Notes Practice Quiz").strip()
    questions = data.get("questions", [])
    if not isinstance(questions, list) or not questions:
        return None

    cleaned_questions = []
    for item in questions:
        if not isinstance(item, dict):
            continue

        q_text = item.get("question", "").strip()
        options = item.get("options", [])
        correct = item.get("correct_answer", "").strip()
        explanation = item.get("explanation", "").strip()

        if not q_text or not isinstance(options, list) or len(options) != 4:
            continue

        options = [str(opt).strip() for opt in options]

        # verify correct answer matches one of the options
        if correct not in options:
            match = next((opt for opt in options if opt.lower() == correct.lower()), None)
            correct = match if match else options[0]

        cleaned_questions.append({
            "question": q_text,
            "options": options,
            "correct_answer": correct,
            "explanation": explanation or "Based on key concepts from the study notes.",
            "difficulty": item.get("difficulty") or difficulty
        })

    if not cleaned_questions:
        return None

    return {
        "title": title,
        "difficulty": difficulty,
        "total_questions": len(cleaned_questions),
        "questions": cleaned_questions
    }


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
