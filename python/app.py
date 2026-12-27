#!/usr/bin/env python3
"""
=============================================================================
VARIO Flask Web Server
=============================================================================
Serves the single-page upload UI and exposes REST API endpoints:

  GET  /                            → index.html (upload page)
  POST /api/upload                  → process CSV, return JSON session data
  GET  /api/map/<session_id>        → serve Folium map HTML (for iframe)
  GET  /api/profile/<session_id>    → serve profile PNG
  GET  /api/prescription/<session_id> → download prescription grid CSV

Run with:
    python app.py
Then open http://localhost:5000
=============================================================================
"""

from flask import (Flask, request, jsonify, Response,
                   render_template, abort, send_file)
from flask_cors import CORS
import traceback
import io
import os

import vario_processor as vp

app = Flask(__name__)
CORS(app)

# ─────────────────────────────────────────────────────────────────────────────
#  Frontend
# ─────────────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html')


# ─────────────────────────────────────────────────────────────────────────────
#  POST /api/upload
#  Accepts: multipart/form-data  field "file" = scan_xxx.csv
#  Returns: JSON with session_id + all analysis data for the frontend
# ─────────────────────────────────────────────────────────────────────────────
@app.route('/api/upload', methods=['POST'])
def upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file field in request'}), 400

    f = request.files['file']
    if not f.filename or not f.filename.lower().endswith('.csv'):
        return jsonify({'error': 'Please upload a .csv file'}), 400

    try:
        csv_bytes = f.read()
        session_id = vp.process_csv(csv_bytes)
        data = vp.get_session(session_id)

        return jsonify({
            'session_id':     session_id,
            'has_gps':        data['has_gps'],
            'takeoff_meta':   data.get('takeoff_meta', {}),
            'dropout_meta':   data.get('dropout_meta', {}),
            'summary':        data['summary'],
            'density_counts': data['density_counts'],
            'timeseries':     data['timeseries'],
            'hotspots':       data['hotspots'],
            'map_meta':       data['map_meta'],
        })
    except ValueError as e:
        return jsonify({'error': str(e)}), 422
    except Exception:
        return jsonify({'error': 'Processing failed', 'detail': traceback.format_exc()}), 500


# ─────────────────────────────────────────────────────────────────────────────
#  GET /api/map/<session_id>
#  Returns Folium satellite map as full HTML page (embedded in iframe)
# ─────────────────────────────────────────────────────────────────────────────
@app.route('/api/map/<session_id>')
def serve_map(session_id):
    data = vp.get_session(session_id)
    if not data:
        abort(404)
    return Response(data['map_html'], mimetype='text/html')


# ─────────────────────────────────────────────────────────────────────────────
#  GET /api/profile/<session_id>
#  Returns profile timeline heatmap as PNG image
# ─────────────────────────────────────────────────────────────────────────────
@app.route('/api/profile/<session_id>')
def serve_profile(session_id):
    data = vp.get_session(session_id)
    if not data:
        abort(404)
    return send_file(
        io.BytesIO(data['profile_png']),
        mimetype='image/png',
        download_name='vario_profile.png'
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /api/prescription/<session_id>
#  Returns prescription grid as downloadable CSV
# ─────────────────────────────────────────────────────────────────────────────
@app.route('/api/prescription/<session_id>')
def serve_prescription(session_id):
    data = vp.get_session(session_id)
    if not data:
        abort(404)
    return Response(
        data['prescription_csv'],
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=prescription_grid.csv'}
    )


# ─────────────────────────────────────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    print("=" * 60)
    print("  VARIO Web App")
    print("  Buka browser: http://localhost:5000")
    print("=" * 60)
    debug_mode = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    app.run(debug=debug_mode, host='0.0.0.0', port=5000)
