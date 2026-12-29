// Serve the production build and forward same-origin browser requests to FastAPI.
import http from 'node:http'
import { readFile } from 'node:fs/promises'
const types={js:'text/javascript',css:'text/css',html:'text/html',svg:'image/svg+xml',woff2:'font/woff2'}
const agent=process.env.API_URL || 'http://127.0.0.1:8003'
const model=process.env.MODEL_URL || 'http://127.0.0.1:8001'
const site=http.createServer(async (req,res)=>{
  const fail=()=>{ if (!res.headersSent) res.writeHead(502); res.end() }
  const path=req.url.split('?')[0]
  if(path.startsWith('/api/')){
    const api=path.slice(4)
    if(!/^\/(ask|health|rides|predict|history(?:\/(?:saved|recent)\/[a-f0-9]{32})?)$/.test(api)){
      res.writeHead(404);res.end();return
    }
    const headers={'content-type':'application/json'}
    if (req.headers.cookie && api!='/rides' && api!='/predict') headers.cookie=req.headers.cookie
    const target=['/rides','/predict'].includes(api)?model:agent
    const upstream=http.request(target+api,{method:req.method,headers},reply=>{
      res.writeHead(reply.statusCode,{...reply.headers,'cache-control':'no-store'})
      reply.pipe(res)
    })
    upstream.setTimeout(140000,()=>upstream.destroy())
    upstream.on('error',fail)
    req.pipe(upstream)
    return
  }
  const file=path==='/'?'/index.html':path
  if(!/^\/(?:assets\/[\w.-]+|index.html)$/.test(file)){res.writeHead(404);res.end();return}
  try{
    const body=await readFile(new URL('./dist'+file,import.meta.url))
    res.writeHead(200,{'content-type':types[file.split('.').pop()]||'application/octet-stream'})
    res.end(body)
  }catch{res.writeHead(404);res.end()}
})
site.listen(Number(process.env.PORT||8510),process.env.HOST||'127.0.0.1')
