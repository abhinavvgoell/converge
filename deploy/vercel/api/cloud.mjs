import {Sandbox} from '@vercel/sandbox'
import {randomBytes,createHash} from 'node:crypto'
const startup = `
exec >/run/converge.log 2>&1
set -ex
cd /sys/fs/cgroup
mkdir -p services
for attempt in {1..50}; do
for pid in $(cat cgroup.procs); do echo $pid > services/cgroup.procs || true; done
echo +memory +cpu +pids > cgroup.subtree_control && break
sleep .1
done
grep -q memory cgroup.subtree_control
cd /vercel
dockerd >/run/converge-docker.log 2>&1 &
for i in {1..30}; do docker info >/dev/null 2>&1 && break; sleep 1; done
docker run --rm --network=none --memory=256m --cpus=1 --pids-limit=64 harness-check:local pass
exec /usr/sbin/runuser -u ubuntu -- .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
`
async function start(s){
 await s.runCommand({cmd:'bash',args:['-c',startup],sudo:true,detached:true})
}
const bridge=`
import sys,json,time,http.client,pathlib,base64
p=pathlib.Path(sys.argv[1])
r=json.loads(p.read_bytes())
p.unlink()
for i in range(90):
 try:
  c=http.client.HTTPConnection('127.0.0.1',8000,timeout=285)
  c.connect()
  break
 except ConnectionRefusedError:time.sleep(.5)
else:sys.exit(3)
c.request(r['method'],r['path'],base64.b64decode(r['body']),r['headers'])
res=c.getresponse()
print(json.dumps([res.status,res.getheader('Content-Type'),res.getheader('Content-Disposition'),base64.b64encode(res.read()).decode()]))
`
export default async function handler(req,res){
 res.setHeader('Cache-Control','private, no-store')
 const fail=(n,detail)=>res.status(n).json({detail})
 const path=String(req.query.route||'').replace(/\/$/,'')
 let id=req.headers.cookie?.match(/(?:^|; )__Host-converge=([a-f0-9]{64})(?:;|$)/)?.[1]
 if(path==='workspace' && req.method==='GET'){
  if(!id)res.setHeader('Set-Cookie','__Host-converge='+randomBytes(32).toString('hex')+'; Secure; HttpOnly; Path=/; SameSite=Lax; Max-Age=604800')
  return res.redirect(302,'/ui/workspace.html')
 }
 if(!id)return fail(401,'Open /workspace to begin.')
 if(!/^(health|projects|ideas|drafts|runs|models|connections|fixtures)(\/[\w.-]+)*$/.test(path)||path.includes('..'))return fail(404,'Unknown route')
 if(!['GET','POST'].includes(req.method)||req.headers['sec-fetch-site']==='cross-site'||(req.method==='POST' && req.headers.origin!=='https://'+req.headers.host))return fail(403,'Use this workspace origin.')
 const headers={'Content-Type':'application/json'}
 if(req.headers['x-converge-session'])headers['X-Converge-Session']=req.headers['x-converge-session']
 const data=[]
 for await(const chunk of req)data.push(Buffer.from(chunk))
 const body=Buffer.concat(data)
 if(body.length>262144)return fail(413,'Request too large')
 const q=new URL(req.url,'https://localhost').searchParams
 q.delete('route')
 const name='ws-'+createHash('sha256').update(id).digest('hex').slice(0,40)
 try{
 const s=await Sandbox.getOrCreate({name,source:{type:'snapshot',snapshotId:'snap_a31aedad757aae5a0b1c9bd5099f'},persistent:true,timeout:1800000,onCreate:start,onResume:start,resume:true})
 const file='/dev/shm/'+randomBytes(24).toString('hex')
 await s.writeFiles([{path:file,content:Buffer.from(JSON.stringify({path:'/'+path+(q.size?'?'+q:''),method:req.method,headers,body:body.toString('base64')}))}])
 const cmd=await s.runCommand('/vercel/.venv/bin/python',['-c',bridge,file])
 if(cmd.exitCode){console.error('bridge',cmd.exitCode);return fail(503,'Workspace is starting. Retry shortly.')}
 const [status,type,disp,value]=JSON.parse(await cmd.stdout())
 if(type)res.setHeader('Content-Type',type)
 if(disp)res.setHeader('Content-Disposition',disp)
 res.status(status).end(Buffer.from(value,'base64'))
 }catch(e){console.error(e.name,e.status,e.message?.slice(0,120));return fail(503,'Cloud capacity unavailable. Please retry later.')}
}
