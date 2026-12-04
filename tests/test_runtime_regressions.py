"""Offline technical failure cases; fixtures are not publications or live search results."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from review_forge.cli import topics
from review_forge.editorial import load_editorial
from review_forge.http import HTTP
from review_forge.publishing import WEB, build_site
from review_forge.refresh import refresh
from review_forge.util import ReviewError, digest, write_json

ROOT=Path(__file__).resolve().parents[1]
EMPTY_FEED=b'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:op="http://a9.com/-/spec/opensearch/1.1/"><op:totalResults>0</op:totalResults></feed>'

class RuntimeRegressions(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.topic=topics()[0]['id']
        source=ROOT/'reviews'/f'{self.topic}.json'
        self.path=self.root/'reviews'/source.name
        self.path.parent.mkdir();shutil.copyfile(source,self.path)

    def inputs(self):
        return ({'year_from':2017,'topics':{self.topic:{'main':'ti:technical-fixture','must_match':[]}}},
                {'schema_version':1,'checked_at':'2026-12-03','topics':{self.topic:[]}})

    def test_invalid_network_feed_does_not_poison_cache(self):
        plan,previous=self.inputs();before=copy.deepcopy(previous);cache=self.root/'cache'
        with patch('review_forge.refresh.HTTP.get',return_value=b'<html>Unavailable</html>'):
            with self.assertRaises(ReviewError):refresh(plan,previous,cache,'2026-12-04')
        self.assertEqual(list(cache.glob('*.xml')),[])
        self.assertEqual(previous,before)

    def test_corrupt_cached_feed_is_refetched_and_validated(self):
        plan,previous=self.inputs();cache=self.root/'cache'
        with patch('review_forge.refresh.HTTP.get',return_value=EMPTY_FEED):
            refresh(plan,previous,cache,'2026-12-04')
        next(cache.glob('*.xml')).write_bytes(b'<html>Interrupted</html>')
        with patch('review_forge.refresh.HTTP.get',return_value=EMPTY_FEED) as get:
            result=refresh(plan,previous,cache,'2026-12-04')
        self.assertEqual(get.call_count,1)
        self.assertEqual(result['topics'],previous['topics'])
        self.assertTrue(all(b'<feed' in p.read_bytes() for p in cache.glob('*.xml')))

    def test_successful_empty_scan_has_a_visible_date(self):
        write_json(self.root/'bibliography/papers.json',{'schema_version':1,'checked_at':'2026-12-04','topics':{self.topic:[]},
            'last_update':{'checked_at':'2026-12-04','window_start':'2026-11-27','topics':{self.topic:{'added':0,'updated':0,'added_ids':[],'updated_ids':[]}}}})
        site=build_site(self.root/'library',self.root/'public')
        topic=json.loads((site/'data/library.json').read_text())['topics'][0]
        self.assertEqual(topic['bibliography_checked_at'],'2026-12-04')
        self.assertEqual(topic['bibliography_coverage']['count'],0)

    def test_asset_urls_change_when_asset_content_changes(self):
        web=self.root/'web';shutil.copytree(WEB,web)
        with patch('review_forge.publishing.WEB',web):
            site=build_site(self.root/'library',self.root/'public')
            old=(site/'index.html').read_text();old_hash=digest((web/'app.js').read_bytes())[:16]
            self.assertIn('app.js?v='+old_hash,old)
            with (web/'app.js').open('a') as f:f.write('\n// Technical cache invalidation fixture.\n')
            build_site(self.root/'library',site)
            new=(site/'index.html').read_text()
            self.assertNotEqual(old,new)
            self.assertNotIn('app.js?v='+old_hash,new)
            self.assertIn('style.css?v='+digest((web/'style.css').read_bytes())[:16],(site/'related.html').read_text())

    def test_retry_after_is_respected(self):
        opener=MagicMock();response=MagicMock();response.__enter__.return_value.read.return_value=b'technical transport fixture'
        opener.open.side_effect=[HTTPError('https://example.org',429,'Rate limited',{'Retry-After':'90'},None),response]
        with patch('review_forge.http.public_url'),patch('urllib.request.build_opener',return_value=opener),patch('time.sleep') as sleep:
            self.assertEqual(HTTP().get('https://example.org'),b'technical transport fixture')
        self.assertIn(90,[c.args[0] for c in sleep.call_args_list])
        self.assertEqual(opener.open.call_count,2)

    def test_long_retry_after_does_not_retry_early(self):
        opener=MagicMock();opener.open.side_effect=HTTPError('https://example.org',429,'Rate limited',{'Retry-After':'3600'},None)
        with patch('review_forge.http.public_url'),patch('urllib.request.build_opener',return_value=opener),patch('time.sleep'):
            with self.assertRaises(ReviewError):HTTP().get('https://example.org')
        self.assertEqual(opener.open.call_count,1)

    def test_comparison_cannot_duplicate_or_omit_a_paper(self):
        original=json.loads(self.path.read_text())
        for rows in [original['comparison']+[original['comparison'][0]],original['comparison'][:-1]]:
            changed=copy.deepcopy(original);changed['comparison']=rows;write_json(self.path,changed)
            with self.assertRaises(ReviewError):load_editorial(self.path)
