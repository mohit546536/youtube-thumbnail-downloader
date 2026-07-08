from flask import Flask, request, render_template, jsonify, Response, stream_with_context
import os
import re
import requests

app = Flask(__name__)

# Ordered from highest to lowest resolution. Not every video has every size —
# maxresdefault only exists for videos uploaded in HD, for example — so we
# probe each one and only report back the ones that actually exist.
THUMBNAIL_QUALITIES = [
    ('maxresdefault', 'Max Resolution', '1280x720'),
    ('sddefault', 'Standard', '640x480'),
    ('hqdefault', 'High Quality', '480x360'),
    ('mqdefault', 'Medium Quality', '320x180'),
    ('default', 'Default', '120x90'),
]

VIDEO_ID_PATTERNS = [
    r'youtube\.com/watch\?v=([a-zA-Z0-9_-]{11})',
    r'youtube\.com/shorts/([a-zA-Z0-9_-]{11})',
    r'youtube\.com/embed/([a-zA-Z0-9_-]{11})',
    r'youtube\.com/v/([a-zA-Z0-9_-]{11})',
    r'youtu\.be/([a-zA-Z0-9_-]{11})',
]


def extract_video_id(url):
    """Pull the 11-character video ID out of any common YouTube URL shape."""
    for pattern in VIDEO_ID_PATTERNS:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/get-thumbnails')
def get_thumbnails():
    """Given a YouTube URL, report back which thumbnail resolutions exist."""
    url = request.args.get('url', '').strip()

    if not url:
        return jsonify({'status': 'error', 'message': 'Paste a YouTube URL first'})

    video_id = extract_video_id(url)
    if not video_id:
        return jsonify({'status': 'error', 'message': "That doesn't look like a YouTube URL"})

    available = []
    for quality, label, dimensions in THUMBNAIL_QUALITIES:
        thumb_url = f'https://img.youtube.com/vi/{video_id}/{quality}.jpg'
        try:
            head = requests.head(thumb_url, timeout=5)
            size = int(head.headers.get('content-length', 0))
            # YouTube serves a tiny grey placeholder (~1-2KB) for resolutions
            # that don't exist for this particular video, so filter those out.
            if head.status_code == 200 and size > 1000:
                available.append({
                    'quality': quality,
                    'label': label,
                    'dimensions': dimensions,
                    'preview_url': thumb_url,
                    'size': size,
                })
        except requests.RequestException:
            continue

    if not available:
        return jsonify({'status': 'error', 'message': 'No thumbnails found for this video'})

    return jsonify({'status': 'success', 'video_id': video_id, 'thumbnails': available})


@app.route('/download-thumbnail')
def download_thumbnail():
    """Stream the actual thumbnail image straight through to the browser."""
    video_id = request.args.get('video_id', '').strip()
    quality = request.args.get('quality', 'maxresdefault').strip()

    if not video_id or not re.fullmatch(r'[a-zA-Z0-9_-]{11}', video_id):
        return jsonify({'status': 'error', 'message': 'Invalid video ID'}), 400

    valid_qualities = [q for q, _, _ in THUMBNAIL_QUALITIES]
    if quality not in valid_qualities:
        return jsonify({'status': 'error', 'message': 'Invalid quality'}), 400

    thumb_url = f'https://img.youtube.com/vi/{video_id}/{quality}.jpg'

    try:
        upstream = requests.get(thumb_url, stream=True, timeout=10)
        if upstream.status_code != 200:
            return jsonify({'status': 'error', 'message': 'Thumbnail not found'}), 404

        filename = f'youtube_thumbnail_{video_id}_{quality}.jpg'

        return Response(
            stream_with_context(upstream.iter_content(chunk_size=8192)),
            content_type=upstream.headers.get('content-type', 'image/jpeg'),
            headers={'Content-Disposition': f'attachment; filename="{filename}"'}
        )
    except requests.RequestException as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug_mode = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    print("=" * 60)
    print("YOUTUBE THUMBNAIL DOWNLOADER")
    print("=" * 60)
    print(f"Server running on port: {port}")
    print("=" * 60)
    app.run(debug=debug_mode, host='0.0.0.0', port=port)
