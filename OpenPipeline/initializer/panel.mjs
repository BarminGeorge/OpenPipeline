import {createServer} from 'node:http'
import {randomBytes} from 'node:crypto'
import {execFile, spawn} from 'node:child_process'
import {promisify} from 'node:util'
import {mkdtemp, readFile, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'

const shell = process.argv[2]
const pipeline = fileURLToPath(new URL('../pipeline', import.meta.url))
const run = (...args) => promisify(execFile)(shell, [pipeline,...args], {
  timeout: 240000, windowsHide: true, cwd: fileURLToPath(new URL('../../', import.meta.url))
})
async function snapshot() {
  const dir = await mkdtemp(join(tmpdir(),'openpipeline-'))
  try {
    const file = join(dir,'setup.html')
    await run('setup','--html','--out',file)
    return (await readFile(file,'utf8')).replace("default-src 'none';","default-src 'none'; connect-src 'self';")
  } finally { await rm(dir,{recursive:true,force:true}) }
}

const path = '/'+randomBytes(24).toString('hex')
let origin, busy = false, idle
function renew() {
  clearTimeout(idle)
  idle = setTimeout(()=>server.close(), 15*60*1000)
}
const server = createServer(async (req,res)=>{
  res.setHeader('Cache-Control','no-store')
  res.setHeader('Referrer-Policy','no-referrer')
  res.setHeader('Content-Security-Policy',"frame-ancestors 'none'")
  const fail = code => { res.writeHead(code); res.end() }
  if ('http://'+req.headers.host !== origin || req.url !== path) return fail(404)
  renew()
  if (busy) return fail(409)
  busy = true
  try {
    if (req.method === 'GET') {
      const [html, catalog] = await Promise.all([snapshot(),run('initialize','--catalog')])
      const models = JSON.stringify(JSON.parse(catalog.stdout)).replaceAll('<','\\u003c')
      res.setHeader('Content-Type','text/html; charset=utf-8')
      return res.end(html.replace('const live=null;',()=> 'const live='+models+';'))
    }
    if (req.method !== 'POST' || req.headers.origin !== origin ||
        req.headers['content-type'] !== 'application/json') return fail(403)
    let body = ''
    for await (const chunk of req) {
      body += chunk
      if (body.length > 512) return fail(413)
    }
    let input
    try { input = JSON.parse(body) } catch { return fail(400) }
    const {harness,model} = input || {}
    if (!['codex','opencode','claude','antigravity'].includes(harness) ||
        typeof model !== 'string' || !/^[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,119}$/.test(model)) return fail(400)
    // The CLI rechecks the ID against the current harness catalog before execution.
    const result = await run('initialize','--harness',harness,'--model',model)
    res.setHeader('Content-Type','text/plain; charset=utf-8')
    res.end(result.stdout.trim().split('\n').at(-1))
  } catch (error) {
    console.error(error.stderr || 'Ошибка запуска OpenPipeline')
    fail(500)
  } finally { busy = false }
})
server.listen(0,'127.0.0.1',()=>{
  origin = 'http://127.0.0.1:'+server.address().port
  console.log(origin+path)
  renew()
  if (process.argv.includes('--no-open')) return
  const opener = {win32:'explorer.exe',darwin:'open'}[process.platform] || 'xdg-open'
  spawn(opener,[origin+path],{windowsHide:true,stdio:'ignore'}).on('error',()=>console.log('Открой адрес вручную.'))
})
