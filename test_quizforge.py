import os
import io
import unittest
from app import app, validate_and_clean_quiz_data


class QuizForgeTestCase(unittest.TestCase):
    def setUp(self):
        app.testing = True
        self.client = app.test_client()

    def test_health_check(self):
        res = self.client.get('/api/health')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data.get('status'), 'ok')

    def test_pages_render(self):
        for route in ['/', '/create', '/quiz', '/results']:
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200)
            self.assertIn(b'QuizForge', res.data)

    def test_txt_extraction(self):
        with open('sample_notes.txt', 'rb') as f:
            res = self.client.post(
                '/api/extract-text',
                data={'file': (io.BytesIO(f.read()), 'sample_notes.txt')},
                content_type='multipart/form-data'
            )
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertTrue(data['success'])
            self.assertGreater(data['word_count'], 100)

    def test_pdf_extraction(self):
        with open('sample_notes.pdf', 'rb') as f:
            res = self.client.post(
                '/api/extract-text',
                data={'file': (io.BytesIO(f.read()), 'sample_notes.pdf')},
                content_type='multipart/form-data'
            )
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertTrue(data['success'])
            self.assertIn('Supervised Learning', data['text'])

    def test_input_validations(self):
        # empty notes
        res = self.client.post('/api/generate-quiz', json={'notes': ''})
        self.assertEqual(res.status_code, 400)

        # short notes
        res = self.client.post('/api/generate-quiz', json={'notes': 'Too short to make questions.'})
        self.assertEqual(res.status_code, 400)

        # missing api key test
        orig_gemini = os.environ.get('GEMINI_API_KEY')
        orig_groq = os.environ.get('GROQ_API_KEY')
        try:
            os.environ['GEMINI_API_KEY'] = ''
            os.environ['GROQ_API_KEY'] = ''
            res = self.client.post('/api/generate-quiz', json={'notes': 'This is a valid long set of study notes specifically written for testing the missing api key response properly.'})
            self.assertEqual(res.status_code, 500)
            self.assertEqual(res.get_json().get('code'), 'MISSING_API_KEY')
        finally:
            if orig_gemini is not None:
                os.environ['GEMINI_API_KEY'] = orig_gemini
            if orig_groq is not None:
                os.environ['GROQ_API_KEY'] = orig_groq

    def test_clean_quiz_schema(self):
        sample_quiz = {
            'title': 'ML Fundamentals',
            'questions': [
                {
                    'question': 'What is supervised learning?',
                    'options': ['Learning with labels', 'Learning without labels', 'Random guess', 'Clustering only'],
                    'correct_answer': 'Learning with labels',
                    'explanation': 'Supervised learning requires labeled ground-truth examples.',
                    'difficulty': 'Medium'
                }
            ]
        }
        cleaned = validate_and_clean_quiz_data(sample_quiz, 1, 'Medium')
        self.assertIsNotNone(cleaned)
        self.assertEqual(cleaned['total_questions'], 1)
        self.assertEqual(cleaned['questions'][0]['correct_answer'], 'Learning with labels')

    def test_candidate_models_filtering(self):
        from unittest.mock import MagicMock
        from app import get_candidate_models, DEPRECATED_MODELS

        mock_client = MagicMock()
        mock_model_1 = MagicMock(id='openai/gpt-oss-20b', active=True)
        mock_model_2 = MagicMock(id='openai/gpt-oss-120b', active=True)
        mock_model_3 = MagicMock(id='llama-3.3-70b-versatile', active=True)
        mock_model_4 = MagicMock(id='llama-3.1-8b-instant', active=True)
        mock_model_5 = MagicMock(id='mixtral-8x7b-32768', active=True)
        mock_client.models.list.return_value.data = [
            mock_model_1, mock_model_2, mock_model_3, mock_model_4, mock_model_5
        ]

        candidates = get_candidate_models(mock_client)
        # Primary should be openai/gpt-oss-20b
        self.assertEqual(candidates[0], 'openai/gpt-oss-20b')
        # Fallback should be openai/gpt-oss-120b
        self.assertIn('openai/gpt-oss-120b', candidates)
        # Deprecated models must never be in candidates
        for dep in DEPRECATED_MODELS:
            self.assertNotIn(dep, candidates)


if __name__ == '__main__':
    unittest.main()
