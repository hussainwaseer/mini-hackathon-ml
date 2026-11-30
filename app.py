import os
import json
import re
import io
import logging
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv
import pypdf

try:
    from groq import (
        Groq,
        APIError,
        APIStatusError,
        RateLimitError,
        AuthenticationError,
        BadRequestError,
        NotFoundError,
    )
except ImportError:
    Groq = None
    APIError = Exception
    APIStatusError = Exception
    RateLimitError = Exception
    AuthenticationError = Exception
    BadRequestError = Exception
    NotFoundError = Exception

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

app = Flask(__name__)
app.logger.setLevel(logging.INFO)
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20MB limit

# Deprecated Groq model IDs that should never be used or retried
DEPRECATED_MODELS = {
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
    "llama3-70b-8192",
    "llama3-8b-8192",
    "mixtral-8x7b-instruct",
}


def get_candidate_models(client):
    """
    Queries Groq Models API dynamically to check available models.
    Sets 'openai/gpt-oss-20b' as primary if the account has access.
    Sets 'openai/gpt-oss-120b' as fallback if the account has access.
    Removes all deprecated model IDs.
    """
    available_ids = set()
    try:
        models_resp = client.models.list()
        for m in getattr(models_resp, 'data', []):
            mid = getattr(m, 'id', None)
            is_active = getattr(m, 'active', True)
            if mid and is_active:
                available_ids.add(mid)
        app.logger.info(f"Available Groq models from API ({len(available_ids)} total): {sorted(available_ids)}")
    except Exception as e:
        app.logger.warning(f"Could not query Groq Models API: {e}")

    candidates = []

    # 1. Primary model: openai/gpt-oss-20b (provided account has access)
    primary = "openai/gpt-oss-20b"
    if not available_ids or primary in available_ids:
        candidates.append(primary)

    # 2. Fallback model: openai/gpt-oss-120b (only if account has access)
    fallback = "openai/gpt-oss-120b"
    if available_ids:
        if fallback in available_ids and fallback not in candidates:
            candidates.append(fallback)
    else:
        candidates.append(fallback)

    # Allow custom GROQ_MODEL from env if supported and not deprecated
    configured_model = os.getenv("GROQ_MODEL", "").strip()
    if configured_model and configured_model not in DEPRECATED_MODELS:
        if not available_ids or configured_model in available_ids:
            if configured_model not in candidates:
                candidates.append(configured_model)

    # If neither primary nor fallback was found in available_ids, look for other chat models
    if not candidates and available_ids:
        for mid in sorted(available_ids):
            if mid not in DEPRECATED_MODELS and any(prefix in mid for prefix in ["gpt", "qwen", "llama"]):
                candidates.append(mid)

    # Strictly filter out any deprecated models
    filtered = [m for m in candidates if m not in DEPRECATED_MODELS]
    app.logger.info(f"Selected Groq models for quiz generation (in order): {filtered}")
    return filtered


def get_groq_client():
    key = os.getenv("GROQ_API_KEY", "").strip() or os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    try:
        if Groq is None:
            app.logger.error("Groq library is not installed. Please run: pip install groq")
            return None
        return Groq(api_key=key)
    except Exception as e:
        app.logger.error(f"Error creating Groq client: {e}")
        return None


# Backward-compatible alias
def get_gemini_client():
    return get_groq_client()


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
    key = os.getenv("GROQ_API_KEY", "").strip() or os.getenv("GEMINI_API_KEY", "").strip()
    return jsonify({
        "status": "ok",
        "service": "QuizForge AI Backend (Groq Powered)",
        "provider": "Groq",
        "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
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

    api_key = os.getenv("GROQ_API_KEY", "").strip() or os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return jsonify({
            "error": "Groq API key is not configured. Please add GROQ_API_KEY to your .env file or Settings.",
            "code": "MISSING_API_KEY"
        }), 500

    client = get_groq_client()
    if not client:
        return jsonify({"error": "Could not initialize Groq client. Check your API key."}), 500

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

    # model fallback list checked dynamically against Groq Models API
    models_to_try = get_candidate_models(client)
    if not models_to_try:
        app.logger.error("No supported Groq models available for your account.")
        return jsonify({"error": "No supported Groq models available for your account."}), 502

    last_error = None
    last_status_code = 502

    for model_name in models_to_try:
        app.logger.info(f"Generating quiz using model: {model_name}")
        try:
            chat_completion = client.chat.completions.create(
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert quiz generator. Return ONLY a valid JSON object adhering strictly to the user schema without any markdown formatting, preamble, or commentary."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                model=model_name,
                temperature=0.3,
                response_format={"type": "json_object"}
            )

            raw_text = chat_completion.choices[0].message.content or ""
            # strip markdown backticks if any
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.MULTILINE)
            raw_text = re.sub(r"\s*```$", "", raw_text.strip(), flags=re.MULTILINE)

            quiz_data = json.loads(raw_text)
            validated = validate_and_clean_quiz_data(quiz_data, num_questions, difficulty)
            if validated:
                app.logger.info(f"Successfully generated quiz using model: {model_name}")
                return jsonify(validated)
            else:
                app.logger.warning(f"Model {model_name} response failed quiz validation.")
                last_error = "Model response failed quiz data validation."
                continue

        except BadRequestError as e:
            # HTTP 400: Malformed request or parameters. Do not repeatedly retry 400 errors.
            app.logger.error(f"Groq bad request error (400) with model {model_name}: {e}")
            last_error = f"Invalid request to Groq API (400): {getattr(e, 'message', str(e))}"
            last_status_code = 400
            break

        except NotFoundError as e:
            # HTTP 404: Model not found or no access. Do not repeatedly retry this model.
            app.logger.warning(f"Groq model not found (404) for model {model_name}: {e}")
            last_error = f"Model '{model_name}' was not found (404)."
            last_status_code = 404
            continue

        except AuthenticationError as e:
            app.logger.error(f"Groq authentication error with model {model_name}: {e}")
            last_error = "Invalid Groq API key. Please check your key in .env or Settings."
            last_status_code = 401
            break

        except RateLimitError as e:
            # HTTP 429: Handled separately from 503
            app.logger.warning(f"Groq rate limit (429) hit for model {model_name}: {e}")
            last_error = f"Groq API rate limit reached (429) for model {model_name}. Please wait a moment and try again."
            last_status_code = 429
            continue

        except APIStatusError as e:
            status = getattr(e, "status_code", None)
            if status == 503:
                # HTTP 503: Handled separately from 429
                app.logger.warning(f"Groq service temporarily unavailable (503) for model {model_name}: {e}")
                last_error = f"Groq service is temporarily unavailable (503) for model {model_name}. Please try again shortly."
                last_status_code = 503
                continue
            elif status == 429:
                app.logger.warning(f"Groq rate limit (429) hit for model {model_name}: {e}")
                last_error = f"Groq API rate limit reached (429) for model {model_name}."
                last_status_code = 429
                continue
            elif status == 400:
                app.logger.error(f"Groq bad request error (400) with model {model_name}: {e}")
                last_error = f"Invalid request to Groq API (400): {getattr(e, 'message', str(e))}"
                last_status_code = 400
                break
            elif status == 404:
                app.logger.warning(f"Groq model not found (404) for model {model_name}: {e}")
                last_error = f"Model '{model_name}' was not found (404)."
                last_status_code = 404
                continue
            else:
                app.logger.warning(f"Groq API status error ({status}) with model {model_name}: {e}")
                last_error = str(e)
                last_status_code = status or 502
                continue

        except APIError as e:
            app.logger.warning(f"Groq API error with model {model_name}: {e}")
            last_error = str(e)
            continue

        except json.JSONDecodeError as e:
            app.logger.warning(f"Failed to parse JSON from {model_name}: {e}")
            last_error = f"Model {model_name} returned malformed JSON response."
            continue

        except Exception as e:
            app.logger.warning(f"Quiz generation error with {model_name}: {e}")
            last_error = str(e)
            continue

    response_code = last_status_code if last_status_code in [400, 401, 404, 429, 503] else 502
    err_msg = f"Groq API Error: {last_error or 'Failed to generate quiz.'}"
    return jsonify({"error": err_msg}), response_code


@app.route("/api/save-key", methods=["POST"])
def save_key():
    data = request.get_json(silent=True) or {}
    api_key = data.get("api_key", "").strip()
    if not api_key:
        return jsonify({"error": "API Key cannot be empty."}), 400

    # test key before persisting
    try:
        if Groq is None:
            return jsonify({"error": "Groq library is not installed on the server."}), 500

        test_client = Groq(api_key=api_key)
        candidates = get_candidate_models(test_client)
        test_model = candidates[0] if candidates else os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        test_client.chat.completions.create(
            messages=[{"role": "user", "content": "ping"}],
            model=test_model,
            max_tokens=5
        )
    except Exception as e:
        return jsonify({"error": f"Invalid Groq API Key or verification failed: {str(e)}"}), 400

    os.environ["GROQ_API_KEY"] = api_key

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
            if line.startswith("GROQ_API_KEY="):
                new_lines.append(f"GROQ_API_KEY={api_key}\n")
                saved = True
            else:
                new_lines.append(line)
        if not saved:
            new_lines.append(f"GROQ_API_KEY={api_key}\n")

        with open(env_path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
    except Exception as e:
        app.logger.warning(f"Could not update .env file: {e}")

    return jsonify({"success": True, "message": "Groq API key saved and verified!"})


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
