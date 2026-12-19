#!/usr/bin/env python3
"""Run against the disposable QEMU image with the notebook forward."""
import socket, json, time, http.client
addr=('127.0.0.1',8080)
def client():
    return socket.create_connection(addr,timeout=5)

def request(path='health',body=b'',origin='http://127.0.0.1:8080',extra=b'',split=False):
    verb='POST' if body else 'GET'
    header=f'{verb} /{path} HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n'.encode()+extra
    if body:
        header+=f'Origin: {origin}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n'.encode()
    header+=b'\r\n'
    with client() as s:
        if split:
            pos=body.index('é'.encode())+1
            for part in (header[:1],header[1:-1],header[-1:]+body[:pos],body[pos:]):
                s.sendall(part)
                time.sleep(.06)
        else:
            s.sendall(header+body)
        r=http.client.HTTPResponse(s)
        r.begin()
        data=r.read()
        assert len(data)==int(r.getheader('Content-Length'))
        print(verb,'/'+path,r.status,len(data),'bytes',flush=True)
        if not path: return r.status,data
        return r.status,json.loads(data)

if __name__=='__main__':
    assert request()==(200,dict(service='notebook'))
    assert b'Notebook' in request('')[1]
    with client() as spare:
        spare.sendall(b'GE')
        assert request()[0]==200
    note=dict(op='create',title='Café',folder='Design',body='Text in two fragments')
    body=json.dumps(note,ensure_ascii=False).encode()
    status,result=request('api',body,split=True)
    assert status==200 and result['title']==note['title'] and result['revision']==1
    assert result['id']==request('api/notes')[1]['items'][0]['id']
    assert request('api',body,origin='http://localhost:8080')[0]==400
    assert request('api',body,extra=b'Content-Length: 12\r\n')[0]==400
    assert request('api',body,extra=b'Transfer-Encoding: chunked\r\n')[0]==400
    assert request('api',b'{')[0]==400
    assert request('api',b'{"op":"check"}')[0]==400
    assert request('missing')[0]==404
    assert request()[0]==200
    print('Framing, split UTF-8, SQLite round trip, origin, disconnect and recovery passed.')
