import datetime as dt
import unittest
from grounded_news_v1 import _rejection_reason, _normalize_story

class NewsIndexTests(unittest.TestCase):
    def test_index_cannot_substantiate_a_new_launch(self):
        now=dt.datetime(2026,12,2,tzinfo=dt.timezone.utc)
        raw={'headline':'Example launch','publisher':'Anthropic',
             'published_at':now.isoformat(),'original_publication_verified':True,
             'summary':'A specific source must support this purported new announcement. '*3,
             'facts':['A fact','Another fact']}
        for url in ('https://www.anthropic.com/news/announcements',
                    'https://www.anthropic.com/news/announcements/?page=2'):
            raw['source_url']=url
            self.assertEqual(_rejection_reason(raw,now),'invalid_source_url')
            self.assertIsNone(_normalize_story(raw,now))
        raw['source_url']='https://www.anthropic.com/news/specific-announcement'
        self.assertEqual(_rejection_reason(raw,now),'')
        self.assertIsNotNone(_normalize_story(raw,now))
