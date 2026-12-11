import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path
import pytest
from verify_publication import check, BASE


def test_hashed_release_enclosure_verified_and_short_episode_rejected():
    date = '2026-12-11'
    url = 'https://github.com/aisimplify333/Daily-ai-News/releases/download/media-2026-12/0123456789abcdef-podcast_2026-12-11.mp3'
    def getter(address, headers=None, limit=None):
        if address.endswith('feed.xml'):
            return 200, {}, f'<rss xmlns:i="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><item><title>Friday</title><enclosure url="{url}"/><i:duration>{seconds}</i:duration></item></channel></rss>'.encode()
        if address == url:
            return 206, {}, b'ID3' + b'x' * 200
        return 200, {}, f'<audio src="{url}"></audio>'.encode()
    seconds = 1440
    assert check(date, getter)['audio_url'] == url
    seconds = 1320
    with pytest.raises(RuntimeError, match='exceed 22'):
        check(date, getter)


@pytest.mark.parametrize("corrected", [False, True])
def test_archive_build_preserves_sources_and_rewrites_feed_and_pages(tmp_path, monkeypatch, corrected):
    monkeypatch.setenv('GITHUB_REPOSITORY', 'aisimplify333/Daily-ai-News')
    monkeypatch.setenv('GITHUB_SHA', 'head')
    import publish_media_archive as archive
    monkeypatch.chdir(tmp_path)
    audio = Path('episode_audio/' + ('corrected/' if corrected else '') + 'podcast_2026-12-11.mp3')
    audio.parent.mkdir(parents=True); audio.write_bytes(b'ID3' + b'x' * 200)
    art = Path('episode_art/2026-12-11.png'); art.parent.mkdir(); art.write_bytes(b'picture')
    Path('feed.xml').write_text(f'<rss><channel><item><guid isPermaLink="false">{BASE}/episode_audio/podcast_2026-12-11.mp3</guid><enclosure url="{BASE}/{audio}"/></item></channel></rss>')
    page = Path('episodes/2026-12-11/index.html'); page.parent.mkdir(parents=True)
    page.write_text(f'<audio src="../../{audio}"></audio><img src="/Daily-ai-News/{art}">')
    audio.with_suffix('.txt').write_text('Preserved transcript')
    uploaded = []
    def gh(*args):
        if args[:2] == ('release', 'view'):
            return '{"assets": []}'
        if args[:2] == ('release', 'upload'):
            uploaded.append(Path(args[3]).name)
        return ''
    monkeypatch.setattr(archive, 'gh', gh)
    monkeypatch.setattr(archive.urllib.request, 'urlopen', lambda *a, **k: io.BytesIO(b'ID3' + b'x' * 200))
    archive.main()
    report = json.loads(Path('media_migration_report.json').read_text())
    assert len(uploaded) == report['media_count'] == 2
    new_url = report['mapping'][str(audio)]
    assert ET.parse('_site/feed.xml').find('.//enclosure').get('url') == new_url
    guid = ET.parse('_site/feed.xml').find('.//guid')
    assert guid.text == f'{BASE}/episode_audio/podcast_2026-12-11.mp3'
    assert guid.attrib == {'isPermaLink': 'false'}
    html = (Path('_site') / page).read_text()
    assert new_url in html and report['mapping'][str(art)] in html
    assert audio.read_bytes().startswith(b'ID3') and art.read_bytes() == b'picture'
    assert not (Path('_site') / audio).exists()
    assert (Path('_site') / audio.with_suffix('.txt')).read_text() == 'Preserved transcript'

    redirect = Path('_site/404.html').read_text()
    assert '/Daily-ai-News/' + str(audio) in redirect
    assert new_url in redirect
