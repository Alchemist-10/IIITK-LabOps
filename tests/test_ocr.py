from pathlib import Path
import shutil

import pytest
from conftest import login, propose
from labops.config import Settings
from labops.database import Database, SchemaRevision, User
from labops.onboarding import read_document


SCAN = Path(__file__).with_name('fixtures') / 'scanned-manual.pdf'


@pytest.mark.skipif(not shutil.which('tesseract') or not shutil.which('pdftoppm'), reason='Native OCR tools not installed')
def test_native_ocr_of_image_only_pdf():
    pages, recognized = read_document(SCAN.name, SCAN.read_bytes())
    assert recognized == [1]
    assert 'Equipment model: Field D1' in pages[0]
    assert 'Outdoor use is prohibited.' in pages[0]


def test_ocr_source_stays_out_of_planning_until_reviewed(client, monkeypatch):
    import labops.onboarding
    text = 'Equipment model: Field D1\n\nOutdoor use is prohibited.'
    monkeypatch.setattr(labops.onboarding, 'recognize_pages', lambda data, pages: {1: text})
    student, manager = login(client), login(client, manager=True)
    original = SCAN.read_bytes()
    url = '/api/labs/music/documents'
    document = client.post(url, headers=manager, files={'file': (SCAN.name, original, 'application/pdf')}).json()
    assert document['pending_review'] and document['ocr_pages'] == [1]
    source = f'{url}/{document["id"]}'
    assert all(d['id'] != document['id'] for d in client.get(url, headers=student).json())
    preview = next(d for d in client.get(url, headers=manager).json() if d['id'] == document['id'])
    assert preview['pending_review'] and preview['content'] == text
    downloaded = client.get(source + '/original', headers=manager)
    assert downloaded.content == original and downloaded.headers['content-disposition'].startswith('attachment')
    assert client.get(source + '/original', headers=student).status_code == 403
    cross_lab = source.replace('/music/', '/robotics/')
    assert client.get(cross_lab + '/original', headers=manager).status_code == 404
    previous = propose(client, key='before-reviewed-scan', headers=student)
    assert previous['status'] == 'proposed'
    assert client.post(source + '/activate', headers=student).status_code == 403
    assert client.post(cross_lab + '/activate', headers=manager).status_code == 404
    activated = client.post(source + '/activate', headers=manager)
    assert activated.json()['lab_version'] == document['lab_version'] + 1
    assert client.post(source + '/activate', headers=manager).json() == activated.json()
    approval = client.post('/api/labs/music/requests/' + previous['id'] + '/decision',
        headers=manager, json={'decision': 'approve'})
    assert approval.status_code == 409
    current = propose(client, key='after-reviewed-scan', headers=student)
    assert current['status'] != 'proposed'
    assert any(d['id'] == document['id'] and not d['pending_review'] for d in client.get(url, headers=student).json())


def test_schema_upgrade_preserves_legacy_installation(tmp_path):
    db = Database('sqlite:///' + (tmp_path / 'legacy.db').as_posix())
    User.__table__.create(db.engine)
    with db.session() as session:
        session.add(User(id='legacy', email='legacy@example.com', name='Legacy', password_hash='fixture'))
    db.initialize()
    db.initialize()
    with db.session() as session:
        assert session.get(User, 'legacy').name == 'Legacy'
        assert session.get(SchemaRevision, 1) and session.get(SchemaRevision, 2)
    db.engine.dispose()
