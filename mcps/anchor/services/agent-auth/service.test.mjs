import {test} from 'node:test'
import assert from 'node:assert/strict'
import {mkdtemp,writeFile,readFile,symlink,rm} from 'node:fs/promises'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import {buildOps,ops} from './index.mjs'
test('Manifest agrees with read-only operations',async()=>{
  const manifest=JSON.parse(await readFile(new URL('./service.json',import.meta.url)))
  assert.equal(manifest.sensitive,true)
  assert.deepEqual(Object.keys(ops),Object.keys(manifest.operations))
  for(const [name,op] of Object.entries(ops)){
    assert.deepEqual(op.inputSchema,manifest.operations[name].inputSchema)
    assert.equal(manifest.operations[name].class,'read')
    await assert.rejects(op.handler({secret:'invalid'}))
  }
})
test('Reread source without process reload and reject traversal or substituted files',async()=>{
  const root=await mkdtemp(join(tmpdir(),'auth-test-'))
  try {
    const p=join(root,'SKILL.md')
    const read=buildOps(root).read.handler
    for(const value of ['one','two']){
      await writeFile(p,value)
      assert.equal(await read(),value)
    }
    await assert.rejects(read({topic:'../../.env'}))
    await rm(p)
    await symlink('other',p)
    await writeFile(join(root,'other'),'unexpected')
    await assert.rejects(read())
  } finally { await rm(root,{recursive:true}) }
})
