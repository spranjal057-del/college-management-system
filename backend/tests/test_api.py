import unittest
from fastapi.testclient import TestClient
from app.main import app

class ApiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.client = TestClient(app)
    def login(self, email, password):
        r=self.client.post('/api/auth/login',json={'email':email,'password':password})
        self.assertEqual(r.status_code,200,r.text)
        return {'Authorization':'Bearer '+r.json()['access_token']}
    def test_role_logins_and_permissions(self):
        admin=self.login('admin@campus.edu','Admin123!')
        teacher=self.login('teacher@campus.edu','Teacher123!')
        student=self.login('student@campus.edu','Student123!')
        self.assertEqual(self.client.get('/api/dashboard',headers=student).status_code,200)
        self.assertEqual(self.client.post('/api/departments',json={'name':'Denied','code':'DEN'},headers=teacher).status_code,403)
        self.assertEqual(self.client.get('/api/fees',headers=teacher).status_code,403)
        self.assertEqual(self.client.get('/api/auth/me',headers=admin).json()['role'],'admin')
    def test_department_crud(self):
        admin=self.login('admin@campus.edu','Admin123!'); code='T'+__import__('uuid').uuid4().hex[:8]
        created=self.client.post('/api/departments',json={'name':'Test '+code,'code':code},headers=admin)
        self.assertEqual(created.status_code,200,created.text); item=created.json()
        self.assertEqual(self.client.get('/api/departments',headers=admin).status_code,200)
        self.assertEqual(self.client.put(f"/api/departments/{item['id']}",json={'name':'Updated '+code,'code':code},headers=admin).status_code,200)
        self.assertEqual(self.client.delete(f"/api/departments/{item['id']}",headers=admin).status_code,200)

if __name__=='__main__': unittest.main()
