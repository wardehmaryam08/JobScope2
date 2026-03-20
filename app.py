from flask import Flask, render_template, jsonify, request
import os
from src.predict_job_status import JobStatusPredictor

app = Flask(__name__)

# Lazy predictor instance
_predictor = None


def get_predictor():
    global _predictor
    if _predictor is None:
        # allow_missing=True so the server still starts even if models are not present
        try:
            _predictor = JobStatusPredictor(allow_missing=True)
        except Exception as e:
            # If constructor raised (when allow_missing False), create a permissive instance
            print(f"Could not initialize predictor: {e}")
            _predictor = JobStatusPredictor(allow_missing=True)
    return _predictor


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/search')
def search():
    return render_template('search.html')


@app.route('/chatbot')
def chatbot():
    return render_template('chatbot.html')


@app.route('/results')
def results():
    return render_template('results.html')


@app.route('/api/options', methods=['GET'])
def api_options():
    predictor = get_predictor()
    job_titles = []
    educations = []
    if predictor.df is not None:
        if 'Job Title' in predictor.df.columns:
            job_titles = sorted(predictor.df['Job Title'].dropna().unique().tolist())
        if 'Required Education' in predictor.df.columns:
            educations = sorted(predictor.df['Required Education'].dropna().unique().tolist())
    return jsonify({'job_titles': job_titles, 'education_levels': educations})


@app.route('/api/valid-options', methods=['POST'])
def api_valid_options():
    data = request.get_json() or {}
    job_title = data.get('job_title')
    education = data.get('education')

    predictor = get_predictor()
    education_levels = []
    experience_years = []

    if predictor.df is not None and job_title:
        df = predictor.df
        filtered = df[df['Job Title'] == job_title]
        if not filtered.empty:
            education_levels = sorted(filtered['Required Education'].dropna().unique().tolist())
            if education:
                filtered2 = filtered[filtered['Required Education'] == education]
                experience_years = sorted(filtered2['Experience Required (Years)'].dropna().astype(int).unique().tolist())
            else:
                experience_years = sorted(filtered['Experience Required (Years)'].dropna().astype(int).unique().tolist())

    return jsonify({'education_levels': education_levels, 'experience_years': experience_years})


@app.route('/api/predict', methods=['POST'])
def api_predict():
    payload = request.get_json() or {}
    job_title = payload.get('job_title')
    education = payload.get('education')
    experience_years = payload.get('experience_years')

    predictor = get_predictor()

    if predictor.model is None:
        return jsonify({'success': False, 'message': 'Model file not found. Place trained model in ./models/job_status_predictor.pkl'}), 400

    try:
        prediction_text, proba = predictor.predict(job_title, education, int(experience_years))
        # proba is an array of probabilities; construct a basic probabilities dict if mapping exists
        probabilities = None
        if predictor.status_mapping is not None:
            # status_mapping expected to have 'Job Status' column aligned with model classes
            labels = predictor.status_mapping['Job Status'].tolist()
            probabilities = {labels[i]: float(proba[i]) for i in range(min(len(labels), len(proba)))}

        confidence = float(max(proba)) * 100 if proba is not None else None

        return jsonify({
            'success': True,
            'input': {
                'job_title': job_title,
                'education': education,
                'experience_years': experience_years
            },
            'prediction': prediction_text,
            'confidence': confidence,
            'probabilities': probabilities,
            'message': f"The job '{job_title}' is predicted to be {prediction_text}"
        })

    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': 'Server error: ' + str(e)}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
