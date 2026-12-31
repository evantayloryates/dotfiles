import {readFile, realpath} from 'node:fs/promises'
import {join} from 'node:path'
import {homedir} from 'node:os'
import {execFile} from 'node:child_process'
import {promisify} from 'node:util'
const home = homedir()
const root = join(home,'dotfiles/src/agent-auth/skills/taylor-agent-auth')
const topics = ['start','browser','broker','vault','passkeys','rotation','secure-handoff','temporary-files']
export function buildOps(base = root) {
  return {
    read: {
      description: 'Read current agent authentication guidance. No credentials.',
      inputSchema: {type:'object', properties:{topic:{type:'string',enum:topics}},additionalProperties:false},
      handler: async (args={})=>{
        const {topic='start'}=args
        if (!topics.includes(topic) || Object.keys(args).some(k=>k!=='topic')) throw Error('Unknown topic')
        const path = join(await realpath(base),topic==='start'?'SKILL.md':'topics/'+topic+'.md')
        if (await realpath(path)!==path) throw Error('Unexpected documentation link')
        return readFile(path,'utf8')
      }
    },
    check: {
      description:'Check local skill installation and broker availability without unlocking any vault.',
      inputSchema:{type:'object', properties:{},additionalProperties:false},
      handler: async (args={})=>{
        if(Object.keys(args).length) throw Error('No arguments expected')
        const installed={}
        for (const name of ['codex','claude','cursor']) {
          try { installed[name]=await realpath(join(home,'.'+name,'skills/taylor-agent-auth/SKILL.md'))===await realpath(join(base,'SKILL.md')) }
          catch { installed[name]=false }
        }
        let broker='unknown'
        try {
          const {stdout}=await promisify(execFile)(join(home,'dotfiles/bin/op-audit'),['status'],{timeout:4000})
          if(/^broker\s+alive\b/m.test(stdout)) broker='alive'
        } catch {}
        return {installed,broker}
      }
    }
  }
}
export const ops=buildOps()
