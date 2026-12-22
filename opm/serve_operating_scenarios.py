"""Serve the local app and launch resumable OPM configurations on demand."""
import argparse
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import threading
from urllib.parse import urlparse,parse_qs

from operation_config import configuration,key

REPO=Path(__file__).resolve().parents[1]
ROOT=REPO/'opm/lhs-project-operating-v6'
guard=threading.Lock();jobs={}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(REPO/'dist'),**kwargs)
    def end_headers(self):
        self.send_header('Cache-Control','no-store');super().end_headers()
    def json(self,status,payload):
        body=json.dumps(payload).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):
        url=urlparse(self.path)
        if url.path=='/api/operations':
            name=parse_qs(url.query).get('key',[''])[0]
            if not name or any(ch not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for ch in name):return self.json(400,{'error':'Invalid key'})
            output=REPO/'dist/data/operations'/(name+'.json')
            if output.exists():return self.json(200,{'state':'complete','url':'data/operations/'+name+'.json'})
            status=ROOT/name/'status.json'
            if status.exists():return self.json(200,json.loads(status.read_text()))
            if name in jobs:
                process=jobs[name]
                return self.json(200,{'state':'running' if process.poll() is None else 'failed','completed':0,'error':None if process.poll() is None else 'Runner stopped; inspect runner.log'})
            return self.json(404,{'error':'Unknown configuration'})
        return super().do_GET()
    def do_POST(self):
        if urlparse(self.path).path!='/api/operations':return self.json(404,{'error':'Unknown endpoint'})
        origin=self.headers.get('Origin')
        if origin and origin!=f'http://{self.headers.get("Host")}':return self.json(403,{'error':'Use this local app origin'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<1024:raise ValueError('Invalid request size')
            config=configuration(**json.loads(self.rfile.read(length)))
        except (ValueError,TypeError) as error:return self.json(400,{'error':str(error)})
        name=key(config);output=REPO/'dist/data/operations'/(name+'.json')
        if output.exists():return self.json(200,{'state':'complete','key':name,'url':'data/operations/'+name+'.json'})
        with guard:
            if any(job.poll() is None and existing!=name for existing,job in jobs.items()):return self.json(409,{'error':'Another OPM configuration is running. Please wait for it to finish.'})
            if name not in jobs or jobs[name].poll() is not None:
                args=['python3','opm/operating_scenarios.py','--rate',str(config['rate']),'--years',str(config['years']),'--alpha',str(int(config['alpha'])),'--geothermal',str(int(config['geothermal'])),'--mode',config['mode'],'--workers',str(self.server.workers)]
                if os.name=='nt':
                    cwd='/mnt/'+REPO.drive[0].lower()+str(REPO)[2:].replace('\\','/')
                    args=['wsl','-d','Ubuntu-24.04','--cd',cwd,'--',*args]
                folder=ROOT/name;folder.mkdir(parents=True,exist_ok=True)
                log=(folder/'runner.log').open('w')
                try:jobs[name]=subprocess.Popen(args,cwd=REPO,stdout=log,stderr=subprocess.STDOUT)
                finally:log.close()
        return self.json(202,{'state':'running','key':name,'completed':0,'total':178 if config['geothermal'] else 89})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=4177);p.add_argument('--workers',type=int,default=8);a=p.parse_args()
    if not 1<=a.workers<=22:raise ValueError('workers must be between 1 and 22')
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler);server.workers=a.workers
    print(f'PressureSpace with OPM controls: http://127.0.0.1:{a.port}/',flush=True);server.serve_forever()
