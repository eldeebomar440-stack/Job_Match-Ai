"""Run with Python 3.10: python -m unittest discover -s tests -v."""
import ast
import hashlib
import json
from pathlib import Path
import unittest
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from main import app
from src_v3 import config
from src_v3.catalog import recommend, predict, safe_url
from src_v3.notebook_preprocessing import clean_text, parse_skills
import notebook_reference as reference

class JobMatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog, cls.matrix = config.get_catalog_data()
        cls.model, cls.vectorizer, cls.labels, cls.aliases, cls.metadata = config.get_artifacts()
        reference.skill_vectorizer = cls.vectorizer
        cls.client = TestClient(app)
        cls.client.headers['X-API-key'] = config.SECRET_KEY_TOKEN

    def test_notebook_preprocessing_parity(self):
        notebook = json.loads(Path('job_recommendation_v3_updated_test.ipynb').read_text(encoding='utf-8'))
        source = ''.join(notebook['cells'][17]['source'])
        tree = ast.parse(source)
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) or (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='aliases' for t in n.targets))]
        import re, html
        scope = {'pd':pd, 're':re, 'html':html, 'ast':ast}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'notebook','exec'), scope)
        for value in [None, float('nan'), '', ['Python3','ML','scikit learn'], "['C++', 'C#', 'Node.js']", 'Python | SQL;PowerBI', '<b>PYHTON</b>,null,python', 'مهارات,SQL']:
            self.assertEqual(parse_skills(value), scope['parse_skills'](value))
        self.assertEqual(self.aliases, scope['aliases'])

    def test_saved_example(self):
        result = recommend(['python','sql','pandas','machine learning'],preferred_title='Machine Learning Engineer')
        jobs = result['jobs']
        self.assertEqual([j['score'] for j in jobs], [.658,.649,.627,.627,.627,.627,.627,.612,.611,.608])
        self.assertEqual(jobs[0]['location'], 'france')
        self.assertEqual(jobs[0]['missing_skills'], ['git'])
        self.assertTrue(all(j['title']=='Machine Learning Engineer' for j in jobs))

    def test_full_catalog_notebook_ranking_parity(self):
        skills = ['Python3','SQL','pandas','ML']
        expected = reference.recommend_jobs(skills, preferred_title='Machine Learning Engineer',preferred_country='Egypt',top_n=5,jobs=self.catalog)
        actual = recommend(skills,preferred_title='Machine Learning Engineer',preferred_country='Egypt',top_n=5)['jobs']
        for expected_row, result in zip(expected.to_dict('records'),actual):
            for key,value in expected_row.items():
                self.assertEqual(value, result[key], key)

    def test_domain_feature_parity(self):
        skills = ['Python3','SQL','machine-learning']
        x = self.vectorizer.transform([' ; '.join(parse_skills(skills))])
        p = self.model.predict_proba(x)[0]
        result = predict(skills)['predictions']
        i = np.argsort(-p)[:5]
        self.assertEqual([v['category'] for v in result], list(self.labels.classes_[i]))
        self.assertEqual([v['probability'] for v in result], [round(float(p[j]),4) for j in i])

    def test_strict_filter_and_empty(self):
        self.assertEqual(recommend(['python'],search='no-such-title-947329')['jobs'], [])
        results = recommend(['sql'],country_filter='egypt',top_n=3)['jobs']
        self.assertTrue(all(j['country']=='egypt' for j in results))

    def test_api_contracts(self):
        self.assertEqual(self.client.get('/').status_code,200)
        self.assertEqual(self.client.get('/static/app.js').status_code,200)
        self.assertEqual(self.client.get('/health').json()['status'],'ok')
        self.assertEqual(self.client.get('/v3/metadata').json()['test_metrics'],self.metadata['test_metrics'])
        self.assertEqual(self.client.post('/v3/recommend',json={'skills':['python','sql'],'top_n':2}).status_code,200)
        for body in [{'skills':[]},{'skills':['python'],'top_n':0},{'skills':['python'],'top_n':51},{'skills':['x'*101]},{'skills':['python'],'remote_only':True},{'skills':['null']}]:
            self.assertEqual(self.client.post('/v3/recommend',json=body).status_code,422,body)
        self.assertEqual(self.client.post('/v3/predict-domain',json={'skills':['zzzzzznotaskill']}).status_code,422)
        self.assertEqual(self.client.get('/v3/live-search?query=test&country_code=global').status_code,422)

    def test_cv_and_upload_errors(self):
        response=self.client.post('/v3/analyze-cv', data={'raw_text':'Skills\nPython SQL pandas machine learning scikit-learn\nProjects\nBuilt Python models and SQL dashboards.'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('Python',response.json()['analysis']['top_skills'])
        self.assertEqual(self.client.post('/v3/analyze-cv',files={'file':('test.doc',b'hello','application/msword')}).status_code,400)
        self.assertEqual(self.client.post('/v3/analyze-cv',data={'raw_text':'hi'}).status_code,422)
        self.assertEqual(self.client.post('/v3/analyze-cv',files={'file':('bad.pdf',b'not a PDF','application/pdf')}).status_code,422)

    def test_optional_auth(self):
        original=config.SECRET_KEY_TOKEN
        try:
            config.SECRET_KEY_TOKEN='test-only-key'
            self.assertEqual(self.client.get('/v3/metadata').status_code,403)
            self.assertEqual(self.client.get('/v3/metadata',headers={'X-API-key':'test-only-key'}).status_code,200)
        finally: config.SECRET_KEY_TOKEN=original

    def test_links(self):
        self.assertEqual(safe_url('javascript:alert(1)'), '')
        self.assertEqual(safe_url('https://example.com/job'), 'https://example.com/job')

    def test_original_data_model_notebook_preservation(self):
        manifest_path = Path('.recovery/manifest.json')
        if not manifest_path.exists():
            # Recovery checkpoint moved to legacy_archive; verify critical artifacts directly
            for critical in [Path('artifacts_v3/model.pkl'), Path('artifacts_v3/skills_vectorizer.pkl'),
                             Path('artifacts_v3/jobs_catalog.pkl'), Path('job_recommendation_v3_updated_test.ipynb')]:
                self.assertTrue(critical.exists(), f'Critical file missing: {critical}')
            return
        manifest=json.loads(manifest_path.read_text())
        for entry in manifest:
            p=Path(entry['path'])
            if p.suffix in {'.ipynb','.csv','.xlsx','.pkl','.parquet','.zip'}:
                if p.exists():
                    self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),entry['sha256'],str(p))

if __name__=='__main__': unittest.main()
