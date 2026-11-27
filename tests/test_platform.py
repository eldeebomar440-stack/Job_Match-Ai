"""Integration tests for user accounts, CV onboarding, personalized recommendations, search, and job tracking."""
import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient


class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        os.environ['JOBMATCH_DB_PATH'] = str(Path(cls._tmp.name) / 'test_jobmatch.db')
        os.environ['JOBMATCH_UPLOADS_DIR'] = str(Path(cls._tmp.name) / 'uploads')
        from main import app
        from src_v3.database import init_db
        init_db()
        cls.app = app

    @classmethod
    def tearDownClass(cls):
        os.environ.pop('JOBMATCH_DB_PATH', None)
        os.environ.pop('JOBMATCH_UPLOADS_DIR', None)
        cls._tmp.cleanup()

    def test_01_auth_lifecycle_and_password_hashing(self):
        with TestClient(self.app) as client:
            # Unauthenticated check
            self.assertEqual(client.get('/auth/me').status_code, 401)
            self.assertEqual(client.get('/api/dashboard').status_code, 401)

            # Register User A without CV (Path B)
            res = client.post('/auth/register', json={
                'full_name': 'Ahmed Sherif',
                'email': 'ahmed@example.com',
                'password': 'StrongPassword123',
                'preferred_job_title': 'Machine Learning Engineer',
                'skills': ['python', 'sql', 'pandas'],
            })
            self.assertEqual(res.status_code, 200, res.text)
            body = res.json()
            self.assertEqual(body['user']['email'], 'ahmed@example.com')
            self.assertEqual(len(body['skills']), 3)

            # Password must be hashed in SQLite
            from src_v3.database import get_user_auth_by_email
            row = get_user_auth_by_email('ahmed@example.com')
            self.assertIsNotNone(row)
            self.assertNotEqual(row['password_hash'], 'StrongPassword123')
            self.assertTrue(row['password_hash'].startswith('$2'))

            # Duplicate email rejected
            dup = client.post('/auth/register', json={
                'full_name': 'Ahmed Copy',
                'email': 'AHMED@example.com',
                'password': 'AnotherPassword123',
            })
            self.assertEqual(dup.status_code, 409)

            # Logout & wrong password & login
            self.assertEqual(client.post('/auth/logout').status_code, 200)
            self.assertEqual(client.get('/auth/me').status_code, 401)
            self.assertEqual(
                client.post('/auth/login', json={'email': 'ahmed@example.com', 'password': 'wrong'}).status_code,
                401,
            )
            ok = client.post('/auth/login', json={'email': 'ahmed@example.com', 'password': 'StrongPassword123'})
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(client.get('/auth/me').status_code, 200)

    def test_02_recommendations_tracking_dedup_and_isolation(self):
        with TestClient(self.app) as client_a, TestClient(self.app) as client_b:
            # Login as User A
            self.assertEqual(
                client_a.post('/auth/login', json={'email': 'ahmed@example.com', 'password': 'StrongPassword123'}).status_code,
                200,
            )

            # Personalized recommendations
            rec1 = client_a.get('/api/recommendations?top_n=5&exclude_seen=true')
            self.assertEqual(rec1.status_code, 200)
            jobs1 = rec1.json()['jobs']
            self.assertEqual(len(jobs1), 5)
            first_job = jobs1[0]
            second_job = jobs1[1]

            # Mark first job viewed & apply to second job
            v_res = client_a.post(f"/api/jobs/{first_job['job_id']}/view", json={
                'job_title': first_job['title'],
                'location': first_job['location'],
                'country': first_job['country'],
                'source': first_job['source'],
                'job_url': first_job['job_url'],
            })
            self.assertEqual(v_res.status_code, 200)

            s_res = client_a.post(f"/api/jobs/{first_job['job_id']}/save", json={
                'job_title': first_job['title'],
                'source': first_job['source'],
            })
            self.assertEqual(s_res.status_code, 200)

            a_res = client_a.post(f"/api/jobs/{second_job['job_id']}/apply", json={
                'job_title': second_job['title'],
                'source': second_job['source'],
                'status': 'Applied',
                'notes': 'Submitted via JobMatch',
            })
            self.assertEqual(a_res.status_code, 200)
            app_id = a_res.json()['application']['id']

            # Update application status
            u_res = client_a.put(f'/api/applications/{app_id}', json={'status': 'Interviewing', 'notes': 'HR call scheduled'})
            self.assertEqual(u_res.status_code, 200)
            self.assertEqual(u_res.json()['application']['status'], 'Interviewing')

            # Recommendations must exclude both viewed and applied jobs
            rec2 = client_a.get('/api/recommendations?top_n=5&exclude_seen=true')
            ids2 = {j['job_id'] for j in rec2.json()['jobs']}
            self.assertNotIn(first_job['job_id'], ids2)
            self.assertNotIn(second_job['job_id'], ids2)

            # Dashboard stats reflect tracking
            dash = client_a.get('/api/dashboard').json()
            self.assertEqual(dash['viewed_count'], 2)  # apply also marks viewed
            self.assertEqual(dash['saved_count'], 1)
            self.assertEqual(dash['applications_count'], 1)
            self.assertEqual(dash['applications_by_status'].get('Interviewing'), 1)

            # Independent catalog search
            srch = client_a.get('/api/search-jobs?q=python&exclude_seen=true&limit=5')
            self.assertEqual(srch.status_code, 200)
            self.assertGreater(srch.json()['total'], 0)
            search_ids = {j['job_id'] for j in srch.json()['jobs']}
            self.assertNotIn(first_job['job_id'], search_ids)

            # Register User B — verify strict isolation
            self.assertEqual(
                client_b.post('/auth/register', json={
                    'full_name': 'Sara Ali',
                    'email': 'sara@example.com',
                    'password': 'SaraPassword123',
                }).status_code,
                200,
            )
            self.assertEqual(len(client_b.get('/api/applications').json()['applications']), 0)
            self.assertEqual(len(client_b.get('/api/saved-jobs').json()['saved_jobs']), 0)
            self.assertEqual(len(client_b.get('/api/viewed-jobs').json()['viewed_jobs']), 0)
            # User B cannot update User A's application
            self.assertEqual(
                client_b.put(f'/api/applications/{app_id}', json={'status': 'Offer'}).status_code,
                404,
            )
            # User B without skills gets needs_skills=True
            rec_b = client_b.get('/api/recommendations').json()
            self.assertTrue(rec_b['needs_skills'])


if __name__ == '__main__':
    unittest.main()
