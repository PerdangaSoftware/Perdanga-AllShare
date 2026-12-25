import os
import re
import shutil
import threading
import time
from datetime import timedelta
from flask import Flask, request, render_template, send_from_directory, jsonify, session, redirect, url_for

app = Flask(__name__)

# Security & Session Configuration
ADMIN_PIN = os.getenv("ADMIN_PIN", "8159")
app.secret_key = os.getenv("SECRET_KEY", "perdanga-allshare-secure-salt-key-9921")
app.permanent_session_lifetime = timedelta(days=7)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
TEMP_FOLDER = os.path.join(BASE_DIR, 'temp')

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['TEMP_FOLDER'] = TEMP_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(TEMP_FOLDER, exist_ok=True)

assembly_lock = threading.Lock()
completed_chunks_map = {}
login_attempts = {}
LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 60

PREVIEW_EXTENSIONS = {
    'image': {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp'},
    'video': {'.mp4', '.webm', '.mov', '.m4v'},
    'audio': {'.mp3', '.wav', '.ogg', '.m4a', '.flac'},
    'pdf': {'.pdf'},
    'text': {'.txt', '.md', '.json', '.log', '.csv', '.xml', '.yml', '.yaml', '.py', '.js', '.css', '.html'},
}

def sanitize_filename(raw_name):
    name = os.path.basename(str(raw_name or '').replace('\\', '/'))
    name = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]+', '_', name).strip(' .')
    if not name or name in ('.', '..'):
        return ''
    return name

def get_preview_type(filename):
    ext = os.path.splitext(filename)[1].lower()
    for kind, exts in PREVIEW_EXTENSIONS.items():
        if ext in exts:
            return kind
    return None

def cleanup_stale_temp_chunks(max_age_seconds=86400):
    cutoff = time.time() - max_age_seconds
    try:
        for entry in os.listdir(TEMP_FOLDER):
            if '_part_' not in entry:
                continue
            path = os.path.join(TEMP_FOLDER, entry)
            if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                try:
                    os.remove(path)
                except OSError:
                    pass
    except OSError:
        pass

cleanup_stale_temp_chunks()

def is_authenticated():
    return session.get('authenticated') is True

def is_safe_path(base_dir, target_path):
    resolved_base = os.path.abspath(base_dir)
    resolved_target = os.path.abspath(target_path)
    return os.path.commonpath([resolved_base]) == os.path.commonpath([resolved_base, resolved_target])

def get_file_size_formatted(size_bytes):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"

@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response

def list_uploaded_files():
    files_info = []
    if os.path.exists(app.config['UPLOAD_FOLDER']):
        entries = []
        for filename in os.listdir(app.config['UPLOAD_FOLDER']):
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            if os.path.isfile(file_path):
                stat = os.stat(file_path)
                entries.append((stat.st_mtime, filename, stat.st_size))
        for mtime, filename, size in sorted(entries, key=lambda x: (-x[0], x[1].lower())):
            files_info.append({
                'name': filename,
                'size': get_file_size_formatted(size),
                'sizeBytes': size,
                'mtime': int(mtime),
                'previewType': get_preview_type(filename),
            })
    return files_info

@app.route('/', methods=['GET'])
def index():
    if not is_authenticated():
        return render_template('index.html', authenticated=False, files=[])
    return render_template('index.html', authenticated=True, files=list_uploaded_files())

@app.route('/api/files', methods=['GET'])
def api_files():
    if not is_authenticated():
        return jsonify({'error': 'Unauthorized'}), 401
    return jsonify({'files': list_uploaded_files()})

@app.route('/login', methods=['POST'])
def login():
    client_ip = request.remote_addr or 'unknown'
    now = time.monotonic()
    attempts = [t for t in login_attempts.get(client_ip, []) if now - t < LOGIN_WINDOW_SECONDS]
    if len(attempts) >= LOGIN_MAX_ATTEMPTS:
        login_attempts[client_ip] = attempts
        return jsonify({'error': 'Too many attempts. Wait a minute.'}), 429

    data = request.get_json(silent=True) or {}
    submitted_pin = str(data.get('pin', '')).strip()

    if submitted_pin == ADMIN_PIN:
        login_attempts.pop(client_ip, None)
        session.permanent = True
        session['authenticated'] = True
        return jsonify({'success': True})

    attempts.append(now)
    login_attempts[client_ip] = attempts
    return jsonify({'error': 'Invalid PIN'}), 403

@app.route('/logout', methods=['POST'])
def logout():
    session.pop('authenticated', None)
    return redirect(url_for('index'))

@app.route('/check-file', methods=['POST'])
def check_file():
    if not is_authenticated():
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json(silent=True) or {}
    raw_filename = data.get('filename', '')
    filename = sanitize_filename(raw_filename)
    if not filename:
        return jsonify({'error': 'Filename missing'}), 400

    target_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if os.path.exists(target_path):
        return jsonify({'exists': True, 'filename': filename})
    return jsonify({'exists': False, 'filename': filename})

@app.route('/abort-upload', methods=['POST'])
def abort_upload():
    if not is_authenticated():
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json(silent=True) or {}
    filename = sanitize_filename(data.get('filename', ''))
    if not filename:
        return jsonify({'success': True})

    with assembly_lock:
        completed_chunks_map.pop(filename, None)

    prefix = f"{filename}_part_"
    for entry in os.listdir(app.config['TEMP_FOLDER']):
        if entry.startswith(prefix):
            part_path = os.path.join(app.config['TEMP_FOLDER'], entry)
            if is_safe_path(app.config['TEMP_FOLDER'], part_path) and os.path.isfile(part_path):
                try:
                    os.remove(part_path)
                except OSError:
                    pass
    return jsonify({'success': True})

@app.route('/upload-chunk', methods=['POST'])
def upload_chunk():
    if not is_authenticated():
        return jsonify({'error': 'Unauthorized'}), 401

    file = request.files.get('file')
    raw_filename = request.form.get('filename', '')
    filename = sanitize_filename(raw_filename)

    try:
        chunk_index = int(request.form.get('chunkIndex', -1))
        total_chunks = int(request.form.get('totalChunks', -1))
    except ValueError:
        return jsonify({'error': 'Invalid parameters'}), 400

    if not file or not filename or chunk_index < 0 or total_chunks <= 0:
        return jsonify({'error': 'Malformed request'}), 400

    final_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)

    if chunk_index == 0 and os.path.exists(final_path):
        return jsonify({'error': 'File already exists'}), 409

    chunk_filename = f"{filename}_part_{chunk_index}"
    chunk_file_path = os.path.join(app.config['TEMP_FOLDER'], chunk_filename)

    if not is_safe_path(app.config['TEMP_FOLDER'], chunk_file_path):
        return jsonify({'error': 'Forbidden target'}), 403

    file.save(chunk_file_path)

    with assembly_lock:
        if filename not in completed_chunks_map:
            completed_chunks_map[filename] = set()
        
        completed_chunks_map[filename].add(chunk_index)
        is_ready = (len(completed_chunks_map[filename]) == total_chunks)

    if is_ready:
        if not is_safe_path(app.config['UPLOAD_FOLDER'], final_path):
            return jsonify({'error': 'Forbidden target'}), 403

        if os.path.exists(final_path):
            return jsonify({'error': 'File already exists'}), 409

        with open(final_path, 'wb') as target_file:
            for i in range(total_chunks):
                part_path = os.path.join(app.config['TEMP_FOLDER'], f"{filename}_part_{i}")
                if os.path.exists(part_path):
                    with open(part_path, 'rb') as source_file:
                        shutil.copyfileobj(source_file, target_file, 1024 * 1024 * 16)
                    os.remove(part_path)

        with assembly_lock:
            completed_chunks_map.pop(filename, None)

        return jsonify({'completed': True})

    return jsonify({'completed': False})

@app.route('/download/<path:filename>')
def download_file(filename):
    if not is_authenticated():
        return "Unauthorized", 401

    safe_name = sanitize_filename(filename)
    target_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_name)

    if not safe_name or not is_safe_path(app.config['UPLOAD_FOLDER'], target_path) or not os.path.isfile(target_path):
        return "File not found or access denied", 404

    inline = request.args.get('inline') == '1'
    return send_from_directory(app.config['UPLOAD_FOLDER'], safe_name, as_attachment=not inline)

@app.route('/delete-file', methods=['POST'])
def delete_file():
    if not is_authenticated():
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json(silent=True) or {}
    raw_filename = data.get('filename', '')

    safe_name = sanitize_filename(raw_filename)
    target_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_name)

    if not safe_name or not is_safe_path(app.config['UPLOAD_FOLDER'], target_path) or not os.path.isfile(target_path):
        return jsonify({'error': 'File not found'}), 404

    try:
        os.remove(target_path)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/delete-all', methods=['POST'])
def delete_all_files():
    if not is_authenticated():
        return jsonify({'error': 'Unauthorized'}), 401

    deleted = 0
    try:
        for filename in os.listdir(app.config['UPLOAD_FOLDER']):
            target_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            if is_safe_path(app.config['UPLOAD_FOLDER'], target_path) and os.path.isfile(target_path):
                os.remove(target_path)
                deleted += 1
        return jsonify({'success': True, 'deleted': deleted})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    port = int(os.getenv("PORT", "8080"))
    app.run(host='0.0.0.0', port=port, threaded=True, debug=False)