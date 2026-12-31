import unittest, threading, http.client, json
from unittest.mock import patch
import portable

class Bridge(unittest.TestCase):
    def start(self,phone):
        self.s=portable.serve(phone,0)
        threading.Thread(target=self.s.serve_forever,daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
    def request(self,path,post=False,token='',action='files'):
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=4)
        c.request('POST' if post else 'GET',path,json.dumps(dict(action=action)) if post else None,{'Origin':'http://'+self.s.host,'X-Finch':token})
        r=c.getresponse();data=r.read();c.close()
        return r.status,data
    def test_ocr_access(self):
        self.start(False)
        self.assertEqual(self.request('/ocr',True)[0],403)
        self.assertEqual(self.request('/ocr',True,self.s.token)[0],400)
        with patch('portable.vision.recognize',return_value=[]) as read:
            c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=4)
            c.request('POST','/ocr',b'abc',{'Origin':'http://'+self.s.host,'X-Finch':self.s.token,'X-Width':'1','X-Height':'1'})
            self.assertEqual(c.getresponse().read(),b'[]')
            c.close()
            read.assert_called_once_with(b'abc',1,1)

    def test_phone(self):
        self.start(True)
        self.assertEqual(self.request('/')[0],200)
        self.assertEqual(self.request('/session')[0],404)
        self.assertEqual(self.request('/ocr',True,self.s.token)[0],403)
        self.assertEqual(self.request('/launch',True,self.s.token)[0],403)
        self.assertEqual(self.request('/../core.py')[0],404)
    def test_desktop(self):
        self.start(False)
        token=json.loads(self.request('/session')[1])['token']
        self.assertEqual(self.request('/launch',True)[0],403)
        self.assertEqual(self.request('/launch',True,token,'unknown')[0],400)
        with patch('portable.launch') as launch:
            self.assertEqual(self.request('/launch',True,token)[0],200)
            launch.assert_called_once_with('files')

    def test_settings_request(self):
        self.start(False)
        with patch('portable.subprocess.Popen') as spawn:
            for action,query,expected in [('controls','select Layout',200),('calc','select Layout',400),
                                           ('controls','bad\nrequest',400),('controls','a'*241,400)]:
                c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=4)
                c.request('POST','/launch',json.dumps(dict(action=action,request=query)),{'Origin':'http://'+self.s.host,'X-Finch':self.s.token})
                self.assertEqual(c.getresponse().status,expected)
                c.close()
            spawn.assert_called_once()
            spawn.return_value.stdin.write.assert_called_once_with(b'"select Layout"')
