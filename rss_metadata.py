"""Keep podcast summary variants consistent after a dated editorial correction."""
import re
import xml.etree.ElementTree as ET


def synchronize_summaries(path):
    tree = ET.parse(path)
    before = [(g.text, dict(g.attrib)) for g in tree.findall('.//item/guid')]
    changed = False
    for item in tree.findall('.//item'):
        enclosure = item.find('enclosure')
        match = re.search(r'podcast_(\d{4}-\d{2}-\d{2})\.mp3$', enclosure.get('url', '')) if enclosure is not None else None
        if not match or match[1] < '2026-12-14':
            continue
        description = item.findtext('description')
        if not description:
            continue
        for child in item:
            if child.tag in ('{http://www.itunes.com/dtds/podcast-1.0.dtd}summary', '{http://purl.org/rss/1.0/modules/content/}encoded') and child.text != description:
                child.text = description
                changed = True
    assert before == [(g.text, dict(g.attrib)) for g in tree.findall('.//item/guid')]
    if changed:
        tree.write(path, encoding='utf-8', xml_declaration=True)
    return changed
