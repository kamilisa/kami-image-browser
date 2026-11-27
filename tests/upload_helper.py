from io import BytesIO
from PIL import Image


def upload(client, csrf, content=None, **metadata):
    token = client.post('/api/extension/token', json={}, headers=csrf).json['token']
    if content is None:
        stream = BytesIO()
        Image.new('RGB', (32, 24), 'blue').save(stream, format='PNG')
        content = stream.getvalue()
    return client.post('/api/extension/upload', headers={'Authorization': 'Bearer '+token},
                       data={'image': (BytesIO(content), 'photo.png'), **metadata})
