import xml.etree.ElementTree as ET
from rss_metadata import synchronize_summaries


def test_corrected_summary_does_not_retain_old_case_or_change_identity(tmp_path):
    path=tmp_path/'feed.xml'
    path.write_text('''<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>
    <item><guid isPermaLink="false">permanent-identity</guid><enclosure url="https://host/podcast_2026-12-14.mp3"/><description>Corrected hypothetical case</description><itunes:summary>Old unsupported case</itunes:summary></item>
    <item><guid>friday</guid><enclosure url="https://host/podcast_2026-12-11.mp3"/><description>Friday description</description><itunes:summary>Preserved Friday summary</itunes:summary></item>
    </channel></rss>''')
    assert synchronize_summaries(path)
    items=ET.parse(path).findall('.//item')
    assert items[0].findtext('{http://www.itunes.com/dtds/podcast-1.0.dtd}summary')=='Corrected hypothetical case'
    assert items[0].find('guid').attrib=={'isPermaLink':'false'}
    assert items[0].findtext('guid')=='permanent-identity'
    assert items[1].findtext('{http://www.itunes.com/dtds/podcast-1.0.dtd}summary')=='Preserved Friday summary'
    assert not synchronize_summaries(path)
